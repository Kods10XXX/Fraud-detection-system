"""
Vélocité temps réel via Redis (Sprint 2).

Principe : un sorted set (ZSET) par compte, où le score est le timestamp de
chaque transaction. On peut ainsi interroger "combien de transactions et quel
montant cumulé dans les X dernières secondes" en O(log n), sans jamais charger
tout l'historique du compte.

Chaque transaction n'est enregistrée qu'une seule fois (`record`), puis on
interroge autant de fenêtres que nécessaire (`get_window_stats`) sans
réinsertion — important pour ne pas fausser les compteurs si plusieurs règles
utilisent des fenêtres différentes (1h pour la vélocité, 24h pour le
structuring, par exemple).
"""
import os
import time
import uuid
import redis


class VelocityStore:
    def __init__(self, host: str | None = None, port: int = 6379, db: int = 0):
        host = host or os.environ.get("REDIS_HOST", "localhost")
        self.r = redis.Redis(host=host, port=port, db=db, decode_responses=True)

    def record(self, account_id: str, amount: float, now: float = None,
               retention_seconds: int = 7 * 24 * 3600) -> None:
        """Enregistre une transaction. `retention_seconds` doit couvrir la plus
        longue fenêtre utilisée par tes règles, pour ne pas purger trop tôt."""
        now = now if now is not None else time.time()
        key = f"velocity:{account_id}"
        member = f"{now}:{amount}:{uuid.uuid4().hex[:8]}"  # suffixe unique anti-collision
        self.r.zadd(key, {member: now})
        self.r.zremrangebyscore(key, 0, now - retention_seconds)
        self.r.expire(key, retention_seconds)

    def get_window_stats(self, account_id: str, window_seconds: int,
                          now: float = None) -> tuple[int, float]:
        """Retourne (nombre de transactions, montant cumulé) sur la fenêtre glissante."""
        now = now if now is not None else time.time()
        key = f"velocity:{account_id}"
        members = self.r.zrangebyscore(key, now - window_seconds, now)
        count = len(members)
        total = sum(float(m.split(":")[1]) for m in members)
        return count, total

    def flush_account(self, account_id: str) -> None:
        """Utilitaire pour les tests : réinitialise l'état d'un compte."""
        self.r.delete(f"velocity:{account_id}")
