# Arquitectura de Russel System Management (RSM), RCE 2.0 y CIE

```text
Russel-System-Map/
├── abrir.py, launch.py, rsm       # Puntos de entrada (servidor HTTP, GTK/WebKit2 y CLI)
├── rsm_core/                      # Núcleo Python
│   ├── api.py                     # API local 127.0.0.1:18763, CSP y terminal segura
│   ├── store.py                   # SQLite WAL, FTS5, exportación schema 3 y seed_demo
│   ├── inventory.py               # Inventario local y métricas en vivo
│   ├── risk.py                    # Motor conservador de riesgo de desinstalación
│   ├── incidents.py, devices.py   # Centro de errores e identificación de discos/USB
│   ├── tracking.py, chat.py       # Estado, tareas, migración idempotente y proxy IA
│   └── rce/                       # Russel Context Engine 2.0
│       ├── engine.py              # Orquestador con caché de lectura (TTL 10 s)
│       ├── classifier.py          # Clasificador semántico jerárquico
│       ├── intent_engine.py       # Intenciones multi-etiqueta
│       ├── question_engine.py     # Preguntas por icono, adaptativas y personalizadas
│       ├── prompt_builder.py      # Prompts estructurados y formato unificado
│       ├── evidence_validator.py  # Procedencia, vigencia y contradicciones
│       ├── privacy_engine.py      # Sanitización recursiva y protección PII/tokens
│       ├── context_optimizer.py   # Deduplicación, límites y estimación de tokens
│       ├── provider_adapter.py    # Adaptación local (Ollama) vs externa
│       └── collectors/            # Recolectores especializados de solo lectura
├── v2/                            # Frontend modular (styles/, js/, vendor/)
├── deployment/                    # Unidades systemd, .desktop y empaquetador .deb
└── tests/                         # Suite unitaria, regresión, seguridad y RCE 2.0
```
