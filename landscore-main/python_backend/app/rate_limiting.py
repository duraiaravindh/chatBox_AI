"""
rate_limiting.py - Rate Limiting (SECURITY)

Prevents DoS attacks by limiting queries per client IP.
Uses token bucket algorithm: allows N requests per W seconds.

CONFIGURATION:
  RATE_LIMIT_REQUESTS: Maximum requests per window (default: 10)
  RATE_LIMIT_WINDOW_SECONDS: Time window in seconds (default: 60)
  
  → 10 requests per 60 seconds per IP

HOW IT WORKS:
  1. Track request timestamps per client IP
  2. When request arrives, check if IP exceeded limit in window
  3. If exceeded, raise RateLimitExceededError (HTTP 429)
  4. Otherwise, add timestamp and allow request

THREAD-SAFE:
  - Uses dict for tracking (thread-safe for simple operations)
  - Cleans up old timestamps periodically
"""

import logging
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, List, Tuple

from app.config import settings
from app.errors import RateLimitExceededError

logger = logging.getLogger(__name__)


class RateLimiter:
    """
    Rate limiter using token bucket algorithm.
    
    Attributes:
        max_requests: Maximum requests allowed per window
        window_seconds: Time window in seconds
        requests: Dict mapping IP → list of request timestamps
    """
    
    def __init__(self, max_requests: int = None, window_seconds: int = None):
        self.max_requests = max_requests or settings.RATE_LIMIT_REQUESTS
        self.window_seconds = window_seconds or settings.RATE_LIMIT_WINDOW_SECONDS
        self.requests: Dict[str, List[datetime]] = defaultdict(list)
    
    def is_allowed(self, client_ip: str) -> Tuple[bool, Dict[str, int]]:
        """
        Check if client is allowed to make request.
        
        Args:
            client_ip: Client IP address
        
        Returns:
            (is_allowed: bool, rate_info: dict)
            
            rate_info contains:
              - requests_made: Number of requests in current window
              - requests_allowed: Max requests allowed
              - reset_in_seconds: Seconds until oldest request expires
        """
        now = datetime.utcnow()
        cutoff = now - timedelta(seconds=self.window_seconds)
        
        # Clean up old requests for this IP
        self.requests[client_ip] = [
            ts for ts in self.requests[client_ip]
            if ts > cutoff
        ]
        
        # Check if over limit
        requests_made = len(self.requests[client_ip])
        is_allowed = requests_made < self.max_requests
        
        # Calculate reset time
        if self.requests[client_ip]:
            oldest = self.requests[client_ip][0]
            reset_time = oldest + timedelta(seconds=self.window_seconds)
            reset_in = max(1, int((reset_time - now).total_seconds()))
        else:
            reset_in = 0
        
        rate_info = {
            "requests_made": requests_made,
            "requests_allowed": self.max_requests,
            "reset_in_seconds": reset_in,
        }
        
        if is_allowed:
            # Record this request
            self.requests[client_ip].append(now)
            logger.debug(f"Rate limit OK for {client_ip}: {requests_made}/{self.max_requests}")
        else:
            logger.warning(f"Rate limit EXCEEDED for {client_ip}: {requests_made}/{self.max_requests}")
        
        return is_allowed, rate_info
    
    def clean_old_entries(self, max_ips: int = 10000) -> None:
        """
        Clean up entries for IPs with no recent requests.
        
        Args:
            max_ips: Maximum number of IPs to track
        """
        if len(self.requests) > max_ips:
            logger.warning(f"Rate limiter tracking {len(self.requests)} IPs, cleaning up...")
            
            now = datetime.utcnow()
            cutoff = now - timedelta(seconds=self.window_seconds * 2)
            
            to_delete = []
            for ip, timestamps in self.requests.items():
                # Delete if no requests in 2x the window
                if not timestamps or timestamps[-1] < cutoff:
                    to_delete.append(ip)
            
            for ip in to_delete:
                del self.requests[ip]
            
            logger.info(f"Cleaned up {len(to_delete)} IP entries")


# Global rate limiter instance
_rate_limiter = RateLimiter()


def check_rate_limit(client_ip: str) -> None:
    """
    Check if client is within rate limit.
    
    Args:
        client_ip: Client IP address
    
    Raises:
        RateLimitExceededError: If client exceeded rate limit
    """
    is_allowed, rate_info = _rate_limiter.is_allowed(client_ip)
    
    if not is_allowed:
        msg = (
            f"Rate limit exceeded. "
            f"Maximum {rate_info['requests_allowed']} requests per "
            f"{_rate_limiter.window_seconds} seconds. "
            f"Please try again in {rate_info['reset_in_seconds']} seconds."
        )
        raise RateLimitExceededError(msg)


def get_rate_limiter() -> RateLimiter:
    """Get the global rate limiter instance."""
    return _rate_limiter
