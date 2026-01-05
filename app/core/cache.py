from typing import Any, Dict, Optional
import time
import json
import redis
from app.core.config import settings
from app.logging.logger_operation import operation_logger

class CacheManager:
    """
    Cache manager for managing resume parsing result cache
    """
    def __init__(self, default_ttl: int = 7200):  # Cache for 2 hour by default
        """
        Initialize cache manager
        :param default_ttl: Default expiration time (seconds)
        """
        try:
            # Use Redis as cache backend, supports multi-process sharing
            redis_url = getattr(settings, 'REDIS_URL', 'redis://localhost:6379/0')
            self.redis_client = redis.from_url(redis_url)
            self.default_ttl = default_ttl
            operation_logger.log_operation(
                event="cache_init",
                status="success",
                resource="redis",
                message=f"Cache manager initialized with default TTL: {default_ttl}s"
            )
        except Exception as e:
            operation_logger.log_operation(
                event="cache_init",
                status="error",
                resource="redis",
                message=f"Failed to initialize cache manager: {str(e)}"
            )
            raise
    
    def get(self, key: str) -> Optional[Dict[str, Any]]:
        """
        Get value from cache
        :param key: Cache key
        :return: Cached value or None (if not exists or expired)
        """
        try:
            cached_value = self.redis_client.get(key)
            if cached_value:
                cached_item = json.loads(cached_value)
                
                # Check if expired (for compatibility with old versions, new versions use Redis TTL feature)
                expiry_time = cached_item.get('expiry_time')
                if expiry_time and time.time() > expiry_time:
                    # Expired, delete the cache item
                    self.redis_client.delete(key)
                    return None
                
                return cached_item.get('value')
            else:
                return None
        except Exception as e:
            return None
     
    def set(self, key: str, value: Dict[str, Any], ttl: Optional[int] = None) -> None:
        """
        Set cache value
        :param key: Cache key
        :param value: Cache value
        :param ttl: Expiration time (seconds), use default if None
        """
        try:
            if ttl is None:
                ttl = self.default_ttl
            
            expiry_time = time.time() + ttl
            
            cache_data = {
                'value': value,
                'expiry_time': expiry_time,
                'created_at': time.time()
            }
            
            # Serialize data to JSON string and store in Redis
            serialized_data = json.dumps(cache_data, default=str)
            # Use Redis EXPIRE feature to set expiration time
            self.redis_client.setex(key, ttl, serialized_data)
        except Exception as e:
            pass
    
    def delete(self, key: str) -> bool:
        """
        Delete value from cache
        :param key: Cache key
        :return: Whether deletion was successful
        """
        try:
            result = self.redis_client.delete(key)
            return result > 0
        except Exception as e:
            return False
    
    def clear_expired(self) -> int:
        """
        Redis handles expiration automatically, this method is kept for compatibility
        :return: Number of items cleared
        """
        # Redis automatically cleans up expired keys, no special handling needed here
        return 0
    
    def clear_all(self) -> None:
        """
        Clear all cache
        """
        try:
            self.redis_client.flushdb()
        except Exception as e:
            pass


# Global cache instance
resume_cache = CacheManager(default_ttl=7200)  # Cache for 2 hour


def get_cached_result(resume_id: str) -> Optional[Dict[str, Any]]:
    """
    Get cached result by resume ID
    :param resume_id: Resume ID
    :return: Cached result or None
    """
    result = resume_cache.get(resume_id)
    operation_logger.log_operation(
        event="get_cached_result",
        status="success" if result is not None else "miss",
        resource=f"redis:{resume_id}",
        resume_id=resume_id,
        message="Retrieved cached result for resume" if result is not None else "No cached result found for resume"
    )
    return result


def set_cached_result(resume_id: str, result: Dict[str, Any], ttl: Optional[int] = None) -> None:
    """
    Cache the result
    :param resume_id: Resume ID
    :param result: Result to cache
    :param ttl: Expiration time (seconds)
    """
    try:
        resume_cache.set(resume_id, result, ttl)
        operation_logger.log_operation(
            event="set_cached_result",
            status="success",
            resource=f"redis:{resume_id}",
            resume_id=resume_id,
            message="Result cached successfully"
        )
    except Exception as e:
        operation_logger.log_operation(
            event="set_cached_result",
            status="error",
            resource=f"redis:{resume_id}",
            resume_id=resume_id,
            message=f"Error caching result: {str(e)}"
        )
        raise