import asyncio
import json
from typing import Any, Dict, Optional
from asyncio import Lock
from contextlib import asynccontextmanager

import aio_pika
from app.core.config import settings
from app.logging.logger_operation import operation_logger

# Define queue configurations to ensure consistent declaration parameters
QUEUE_CONFIGS = {
    "resume_tasks": {"x-max-priority": 10}
}


class ConnectionPool:
    """Connection pool for managing RabbitMQ connections"""
    def __init__(self, max_connections: int = 10):
        self.max_connections = max_connections
        self.connections = []
        self._lock = asyncio.Lock()
        
    async def _is_alive(self, conn):
        """Check if connection is alive by trying to open and close a temporary channel"""
        if conn.is_closed:
            return False
        try:
            # Try to create a temporary channel to verify the connection is alive
            temp_channel = await conn.channel()
            await temp_channel.close()
            return True
        except Exception:
            return False
    
    async def drop_bad_connections(self):
        """Remove all bad connections from the pool"""
        async with self._lock:
            healthy_connections = []
            for conn in self.connections:
                if await self._is_alive(conn):
                    healthy_connections.append(conn)
                else:
                    # Close the bad connection if it's not already closed
                    if not conn.is_closed:
                        try:
                            await conn.close()
                        except:
                            pass  # Ignore errors when closing bad connections
            self.connections = healthy_connections
    
    async def get_connection(self):
        """Get a connection from the pool or create a new one"""
        async with self._lock:
            # First check for healthy connections
            for conn in self.connections:
                if await self._is_alive(conn):
                    return conn
            
            if len(self.connections) < self.max_connections:
                new_conn = await self._create_connection()
                self.connections.append(new_conn)
                return new_conn
            else:
                # If all connections are unhealthy, clean up and create a new one
                self.connections = [conn for conn in self.connections if not conn.is_closed]
                # Try to find any still open connections
                for conn in self.connections:
                    if await self._is_alive(conn):
                        return conn
                # If no healthy connections found, create a new one
                new_conn = await self._create_connection()
                self.connections.append(new_conn)
                return new_conn
    
    async def _create_connection(self):
        """Create a new RabbitMQ connection"""
        rabbitmq_url = getattr(settings, 'RABBITMQ_URL', 'amqp://guest:guest@localhost:5672/')
        return await aio_pika.connect(
            rabbitmq_url,
            heartbeat=120,
            timeout=10,
            client_properties={
                'connection_name': f'queue_pool_conn_{id(self)}'
            }
        )


class QueueManager:
    """RabbitMQ Queue Manager with connection pooling support"""
    
    def __init__(self):
        self._connection_pool = ConnectionPool()
        self._lock = asyncio.Lock()
        self._is_initialized = False
        self._connection_attempts = 0
        self._max_reconnect_attempts = 5
        
        operation_logger.log_operation(
            event="queue_init",
            status="success",
            resource="QueueManager",
            message="Queue manager initialized successfully with connection pooling"
        )
    
    @asynccontextmanager
    async def _get_channel(self):
        """Context manager to get a channel for a single operation"""
        connection = await self._connection_pool.get_connection()
        channel = None
        try:
            channel = await connection.channel()
            yield channel
        except Exception as e:
            error_str = str(e).lower()
            if "channel" in error_str and ("invalid" in error_str or "no active transport" in error_str):
                operation_logger.log_operation(
                    event="queue_channel_operation",
                    status="failed",
                    resource="RabbitMQ",
                    message=f"Channel state error, connection may need reconnection: {str(e)}"
                )
                # Drop bad connections from the pool
                await self._connection_pool.drop_bad_connections()
            else:
                operation_logger.log_operation(
                    event="queue_channel_operation",
                    status="failed",
                    resource="RabbitMQ",
                    message=f"Channel operation failed: {str(e)}"
                )
            raise
        finally:
            if channel:
                try:
                    if not channel.is_closed:
                        await channel.close()
                except Exception as close_error:
                    error_str = str(close_error).lower()
                    if "channel" not in error_str or "closed" not in error_str:
                        operation_logger.log_operation(
                            event="queue_channel_close",
                            status="failed",
                            resource="RabbitMQ",
                            message=f"Error closing channel: {str(close_error)}"
                        )
    
    async def connect(self):
        """Connect to RabbitMQ server - now primarily for initialization"""
        try:
            # Clean up any bad connections before connecting
            await self._connection_pool.drop_bad_connections()
            await self._connection_pool.get_connection()
            
            self._connection_attempts = 0
            
            operation_logger.log_operation(
                event="queue_connect",
                status="success",
                resource="RabbitMQ",
                message="Successfully initialized RabbitMQ connection pool"
            )
        except Exception as e:
            operation_logger.log_operation(
                event="queue_connect",
                status="failed",
                resource="RabbitMQ",
                message=f"Failed to initialize RabbitMQ connection pool: {str(e)}"
            )
            raise
        
    async def disconnect(self):
        """Disconnect from RabbitMQ server"""
        try:
            for conn in self._connection_pool.connections:
                if conn and not conn.is_closed:
                    try:
                        await conn.close()
                    except Exception as e:
                        operation_logger.log_operation(
                            event="queue_connection_close",
                            status="failed",
                            resource="RabbitMQ",
                            message=f"Error closing connection: {str(e)}"
                        )
    
            self._connection_pool.connections.clear()
            self._is_initialized = False
            
            operation_logger.log_operation(
                event="queue_disconnect",
                status="success",
                resource="RabbitMQ",
                message="Successfully disconnected from RabbitMQ server"
            )
        except Exception as e:
            operation_logger.log_operation(
                event="queue_disconnect",
                status="failed",
                resource="RabbitMQ",
                message=f"Failed to disconnect from RabbitMQ server: {str(e)}"
            )
            raise
    
    async def declare_queue(self, queue_name: str, durable: bool = True, max_priority: int = None):
        """Declare a queue"""
        async with self._get_channel() as channel:
            # Use provided max_priority if specified, otherwise use config
            if max_priority is not None:
                queue_arguments = {"x-max-priority": max_priority}
            else:
                queue_arguments = QUEUE_CONFIGS.get(queue_name, {})
            
            try:
                queue = await channel.declare_queue(
                    queue_name,
                    durable=durable,
                    arguments=queue_arguments
                )
                return queue
            except Exception as e:
                error_str = str(e).lower()
                # Check for the specific error about inequivalent arguments
                if "precondition_failed" in error_str and ("x-max-priority" in error_str or "inequivalent arg" in error_str):
                    operation_logger.log_operation(
                        event="queue_declare",
                        status="warning",
                        resource="RabbitMQ",
                        message=f"Queue {queue_name} already exists with different settings. Attempting to use existing queue: {str(e)}"
                    )
                    # If the queue already exists with different settings, just declare with passive=True to verify it exists
                    # and use the same parameters as the existing queue
                    try:
                        # First, try to get the queue with the same arguments as configured
                        existing_queue_config = QUEUE_CONFIGS.get(queue_name, {})
                        if existing_queue_config:
                            queue = await channel.declare_queue(
                                queue_name,
                                durable=durable,
                                arguments=existing_queue_config
                            )
                        else:
                            queue = await channel.declare_queue(
                                queue_name,
                                durable=durable
                            )
                        return queue
                    except:
                        # If that fails, try passive declaration to just verify the queue exists
                        try:
                            queue = await channel.declare_queue(
                                queue_name,
                                durable=durable,
                                passive=True  # Just check if queue exists
                            )
                            return queue
                        except:
                            # If passive declaration also fails, re-raise the original error
                            raise e
                elif "channel" in error_str or "transport" in error_str or "no active" in error_str:
                    operation_logger.log_operation(
                        event="queue_declare",
                        status="failed",
                        resource="RabbitMQ",
                        message=f"Channel/transport error during queue declaration, attempting reconnect: {str(e)}"
                    )
                    # Drop bad connections from the pool before retrying
                    await self._connection_pool.drop_bad_connections()
                    async with self._get_channel() as new_channel:
                        queue = await new_channel.declare_queue(
                            queue_name,
                            durable=durable,
                            arguments=queue_arguments
                        )
                        return queue
                else:
                    raise
    
    async def send_message(self, queue_name: str, message: Any, routing_key: str = None, priority: int = None):
        """Send message to queue"""
        task_id = None
        resume_id = None
        if isinstance(message, dict):
            task_id = message.get('task_id', 'unknown')
            resume_id = message.get('resume_id', 'unknown')
        
        try:
            if isinstance(message, dict):
                message_body = json.dumps(message)
            else:
                message_body = str(message)
            
            routing_key = routing_key or queue_name
            
            # Create message with proper AMQP properties including priority
            amqp_message = aio_pika.Message(
                body=message_body.encode(),
                delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                priority=priority if priority is not None else 2
            )
            
            async with self._get_channel() as channel:
                await channel.default_exchange.publish(
                    amqp_message,
                    routing_key=routing_key,
                )
            
            operation_logger.log_operation(
                event="queue_send_message",
                status="success",
                resource="RabbitMQ",
                message=f"Successfully sent message to queue: {queue_name}",
                task_id=task_id,
                resume_id=resume_id
            )
        except Exception as e:
            error_str = str(e).lower()
            if "channel" in error_str or "transport" in error_str or "no active" in error_str or "invalid state" in error_str:
                operation_logger.log_operation(
                    event="queue_send_message",
                    status="failed",
                    resource="RabbitMQ",
                    message=f"Channel/transport error detected, attempting to retry: {str(e)}"
                )
                
                # Drop bad connections from the pool before retrying
                await self._connection_pool.drop_bad_connections()
                
                if isinstance(message, dict):
                    message_body = json.dumps(message)
                else:
                    message_body = str(message)
                
                routing_key = routing_key or queue_name
                
                amqp_message = aio_pika.Message(
                    body=message_body.encode(),
                    delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
                    priority=priority if priority is not None else 2
                )
                
                async with self._get_channel() as channel:
                    await channel.default_exchange.publish(
                        amqp_message,
                        routing_key=routing_key,
                    )
                
                operation_logger.log_operation(
                    event="queue_send_message",
                    status="success",
                    resource="RabbitMQ",
                    message=f"Successfully sent message to queue after retry: {queue_name}",
                    task_id=task_id,
                    resume_id=resume_id
                )
            else:
                operation_logger.log_operation(
                    event="queue_send_message",
                    status="failed",
                    resource="RabbitMQ",
                    message=f"Failed to send message to queue {queue_name}: {str(e)}",
                    task_id=task_id,
                    resume_id=resume_id
                )
                raise
    
    def consume_messages(self, queue_name: str, callback_func):
        """Start a consumer task with supervision loop - This should be used only in worker processes"""
        async def consumer_supervision_loop():
            max_reconnect_delay = 60  # Maximum reconnection delay of 60 seconds
            base_delay = 1  # Base delay of 1 second
            attempt = 0  # Reconnection attempt counter
            
            while True:  # Outer infinite loop
                connection = None
                channel = None
                consumer_tag = None
                
                try:
                    rabbitmq_url = getattr(settings, 'RABBITMQ_URL', 'amqp://guest:guest@localhost:5672/')
                    
                    # Create a dedicated connection for consumers (separate from publisher connection pool)
                    connection = await aio_pika.connect(
                        rabbitmq_url,
                        heartbeat=120,
                        timeout=10,
                        client_properties={
                            'connection_name': f'queue_consumer_connection_{queue_name}'
                        }
                    )
                    
                    async def wrapped_callback(message: aio_pika.IncomingMessage):
                        """Wrapper callback function to handle message acknowledgment"""
                        
                        try:
                            message_body = message.body.decode()
                            try:
                                data = json.loads(message_body)
                            except json.JSONDecodeError:
                                data = message_body
                            
                            task_id = None
                            resume_id = None
                            if isinstance(data, dict):
                                task_id = data.get('task_id', 'unknown')
                                resume_id = data.get('resume_id', 'unknown')
                            
                            if asyncio.iscoroutinefunction(callback_func):
                                await callback_func(data)
                            else:
                                await asyncio.to_thread(callback_func, data)
                            
                            operation_logger.log_operation(
                                event="queue_message_processing",
                                status="success",
                                resource="RabbitMQ",
                                message=f"Successfully processed message from queue: {queue_name}",
                                task_id=task_id,
                                resume_id=resume_id
                            )
                            
                            await message.ack()
                        except Exception as e:
                            task_id = None
                            resume_id = None
                            try:
                                message_body = message.body.decode()
                                try:
                                    data = json.loads(message_body)
                                except json.JSONDecodeError:
                                    data = message_body
                                
                                if isinstance(data, dict):
                                    task_id = data.get('task_id', 'unknown')
                                    resume_id = data.get('resume_id', 'unknown')
                            except:
                                task_id = 'unknown'
                                resume_id = 'unknown'
                            
                            error_str = str(e).lower()
                            if "channel" in error_str or "transport" in error_str or "no active" in error_str:
                                operation_logger.log_operation(
                                    event="queue_message_processing",
                                    status="failed",
                                    resource="RabbitMQ",
                                    message=f"Channel/transport error during message processing: {str(e)}"
                                )
                                await get_queue_manager()._connection_pool.drop_bad_connections()
                                return
                            
                            operation_logger.log_operation(
                                event="queue_message_processing",
                                status="failed",
                                resource="RabbitMQ",
                                message=f"Error processing message: {str(e)}",
                                task_id=task_id,
                                resume_id=resume_id
                            )
                            
                            try:
                                await message.nack(requeue=False)
                            except Exception as ack_error:
                                ack_error_str = str(ack_error).lower()
                                if "channel" not in ack_error_str and "transport" not in ack_error_str:
                                    operation_logger.log_operation(
                                        event="queue_message_ack",
                                        status="failed",
                                        resource="RabbitMQ",
                                        message=f"Error acknowledging message: {str(ack_error)}"
                                    )
                    
                    # Create a new channel for consumer
                    channel = await connection.channel()
                    await channel.set_qos(prefetch_count=1)
                    
                    # Use declare_queue instead of get_queue to ensure the queue exists
                    queue = await channel.declare_queue(
                        queue_name,
                        durable=True,
                        arguments=QUEUE_CONFIGS.get(queue_name, {})
                    )
                    consumer_tag = await queue.consume(wrapped_callback)
                    
                    operation_logger.log_operation(
                        event="queue_consumer_subscribe",
                        status="success",
                        resource="RabbitMQ",
                        message=f"Consumer successfully subscribed to queue: {queue_name}"
                    )
                    
                    # Keep the consumer running until an exception occurs
                    try:
                        # Use a long-running task to keep the consumer alive
                        while True:
                            await asyncio.sleep(1)
                    except asyncio.CancelledError:
                        # Consumer task was cancelled, exit the loop
                        break  # Break out of outer while loop
                
                except Exception as e:
                    # Catch connection/channel exceptions, explicitly close old connection and channel
                    error_str = str(e).lower()
                    if "channel" in error_str or "transport" in error_str or "no active" in error_str or "connection" in error_str:
                        operation_logger.log_operation(
                            event="queue_consumer_reconnect",
                            status="failed",
                            resource="RabbitMQ",
                            message=f"Connection/channel error in consumer, attempting to reconnect: {str(e)}"
                        )
                        
                        # Explicitly close old connection and channel
                        if consumer_tag and channel:
                            try:
                                await channel.cancel(consumer_tag)
                            except:
                                pass # Ignore errors when canceling consumer
                        
                        if channel and not channel.is_closed:
                            try:
                                await channel.close()
                            except:
                                pass # Ignore errors when closing channel
                        
                        if connection and not connection.is_closed:
                            try:
                                await connection.close()
                            except:
                                pass  # Ignore errors when closing connection
                        
                        # Exponential backoff
                        attempt += 1
                        delay = min(base_delay * (2 ** attempt), max_reconnect_delay)
                        operation_logger.log_operation(
                            event="queue_consumer_reconnect",
                            status="info",
                            resource="RabbitMQ",
                            message=f"Consumer reconnection attempt {attempt}, waiting {delay} seconds"
                        )
                        await asyncio.sleep(delay)
                    
                    else:
                        # Non-connection/channel exception, log error but don't reconnect
                        operation_logger.log_operation(
                            event="queue_consumer_error",
                            status="failed",
                            resource="RabbitMQ",
                            message=f"Non-connection error in consumer: {str(e)}"
                        )
                        break  # Non-connection error, exit loop
                
                # Reset attempt counter
                if attempt > 0:
                    attempt = 0
        
        # Return the coroutine that runs the supervision loop (not the task)
        return consumer_supervision_loop
    
    async def cancel_consumer(self, consumer_task):
        """Cancel consumer task"""
        try:
            if not consumer_task.done():
                consumer_task.cancel()
                try:
                    await consumer_task
                except asyncio.CancelledError:
                    pass  # Expected after cancellation
        except Exception as e:
            operation_logger.log_operation(
                event="queue_cancel_consumer",
                status="failed",
                resource="RabbitMQ",
                message=f"Error canceling consumer task: {str(e)}"
            )



_queue_manager = None


def get_queue_manager():
    """Returns the QueueManager instance for the current process"""
    global _queue_manager
    if _queue_manager is None:
        _queue_manager = QueueManager()
    return _queue_manager


async def init_rabbitmq():
    """Initialize RabbitMQ connection"""
    try:
        queue_manager = get_queue_manager()
        await queue_manager.connect()
    except Exception as e:
        operation_logger.log_operation(
            event="rabbitmq_init",
            status="failed",
            resource="RabbitMQ",
            message=f"Failed to initialize RabbitMQ: {str(e)}"
        )
        raise


async def close_rabbitmq():
    """Close RabbitMQ connection"""
    global _queue_manager
    if _queue_manager:
        try:
            await _queue_manager.disconnect()
        except Exception as e:
            operation_logger.log_operation(
                event="rabbitmq_close",
                status="failed",
                resource="RabbitMQ",
                message=f"Error closing RabbitMQ connection: {str(e)}"
            )
        finally:
            _queue_manager = None