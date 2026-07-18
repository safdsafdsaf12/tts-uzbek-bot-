from redis import Redis
from rq import Queue

from tts_core.config import settings


def get_queue() -> Queue:
    redis_conn = Redis.from_url(settings.redis_url)
    return Queue("tts", connection=redis_conn)

