# Russel Context Engine 2.0 (RCE 2.0)

## Flujo de ejecución

`Selección de componente → classifier.py → intent_engine.py → collectors/* → evidence_validator.py → context_optimizer.py → privacy_engine.py → prompt_builder.py`

## Operaciones disponibles (API y CLI `./rsm`, solo lectura)

- `rceClassify`: clasifica cualquier nodo, ruta o sección del mapa.
- `rceQuestions`: genera preguntas por perfil de icono (12 perfiles), preguntas adaptativas en tiempo real y preguntas personalizadas con 22 variables dinámicas.
- `rceContext`: recopila evidencias estandarizadas (`id`, `nombre`, `valor`, `unidad`, `fuente`, `fecha_observacion`, `fecha_recopilacion`, `verificacion`, `confianza`, `vigencia`, `limitaciones`).
- `rcePrompt`: construye el prompt final con estimación aproximada de tokens y registro de datos sensibles excluidos.

## Limitaciones declaradas

- La estimación de tokens es heurística (~4 caracteres/token) cuando no existe tokenizador local del modelo.
- El contenido de archivos personales nunca se envía automáticamente a proveedores externos.
