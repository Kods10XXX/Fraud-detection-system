# Fraud Detection System

Système de détection de fraude en temps réel pour un mobile wallet PayVago (marché tunisien, exigences BCT / TUNPAY / CTAF).

## Modules

| Dossier | Rôle |
|---------|------|
| [`fds-mobile-wallet`](fds-mobile-wallet/) | Feature engineering, règles, scoring ML, API FastAPI, Docker / Kafka |
| [`fds-backoffice`](fds-backoffice/) | Back-office Spring Boot (dashboard, Kafka, persistance H2) |

Voir le README du wallet pour l’installation, les sprints et le lancement de la stack.
