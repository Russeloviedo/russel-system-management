"""Registro extensible de perfiles especializados para Component Intelligence Engine (CIE)."""

from __future__ import annotations

from typing import Any

# Cada perfil define: id, category, subcategory, collectors, required_evidences, questions (5 con contrato)
PROFILES: dict[str, dict[str, Any]] = {
    "cat_hardware": {
        "category": "Hardware",
        "subcategory": "Componentes físicos",
        "collectors": ["hardware", "performance"],
        "questions": [
            ("ch_list", "Conocimiento", "¿Qué componentes físicos están detectados en la sección de Hardware?", [], []),
            ("ch_health", "Diagnóstico", "¿Alguno de los componentes de Hardware presenta temperaturas o errores anormales?", [], []),
            ("ch_bot", "Rendimiento", "¿Existe algún cuello de botella general entre CPU, GPU, RAM y almacenamiento?", [], []),
            ("ch_compat", "Compatibilidad", "¿Qué capacidades de expansión o actualización admite el equipo?", [], []),
            ("ch_maint", "Mantenimiento", "¿Qué comprobaciones periódicas recomiendas para el hardware del equipo?", [], []),
        ],
    },
    "cat_storage": {
        "category": "Almacenamiento",
        "subcategory": "Unidades",
        "collectors": ["storage", "incidents"],
        "questions": [
            ("cs_list", "Conocimiento", "¿Qué unidades y particiones están conectadas en este momento?", [], []),
            ("cs_space", "Mantenimiento", "¿Cuánto espacio libre queda en las unidades principales?", [], []),
            ("cs_err", "Diagnóstico", "¿Se han detectado errores de I/O o desmontajes incorrectos?", [], []),
            ("cs_bak", "Seguridad", "¿Qué unidades contienen datos críticos que requieren respaldo?", [], []),
            ("cs_opt", "Optimización", "¿Cómo distribuir mejor proyectos y archivos entre SSD/NVMe y HDD?", [], []),
        ],
    },
    "cat_networks": {
        "category": "Redes",
        "subcategory": "Conectividad e interfaces",
        "collectors": ["networks", "security"],
        "questions": [
            ("cn_list", "Conocimiento", "¿Qué interfaces físicas, Wi-Fi y VPN están activas?", [], []),
            ("cn_ports", "Seguridad", "¿Qué puertos locales están en escucha actualmente?", [], []),
            ("cn_err", "Diagnóstico", "¿Existen errores recientes de red o DNS?", [], []),
            ("cn_vpn", "Compatibilidad", "¿Cómo está operando la VPN frente a la red local?", [], []),
            ("cn_fw", "Seguridad", "¿Qué reglas de firewall protegen las interfaces activas?", [], []),
        ],
    },
    "cat_security": {
        "category": "Seguridad",
        "subcategory": "Protección y auditoría",
        "collectors": ["security", "incidents"],
        "questions": [
            ("csec_ov", "Seguridad", "¿Qué mecanismos de protección (firewall, AppArmor, respaldos) están verificados?", ["sec_items"], []),
            ("csec_inc", "Diagnóstico", "¿Hay incidentes de seguridad o autenticación activos?", [], []),
            ("csec_upd", "Mantenimiento", "¿Existen actualizaciones de seguridad pendientes?", [], []),
            ("csec_bak", "Seguridad", "¿Cuándo se realizó el último respaldo verificado?", [], []),
            ("csec_aud", "Diagnóstico", "¿Qué comprobaciones de solo lectura faltan por verificar?", [], []),
        ],
    },
    "sensor_hardware": {
        "category": "Hardware",
        "subcategory": "Sensores",
        "collectors": ["performance"],
        "questions": [
            ("sen_comp", "Conocimiento", "¿Qué componente está midiendo el sensor «{nombre}»?", [], []),
            ("sen_val", "Rendimiento", "¿Qué unidad y valores registra actualmente «{nombre}»?", [], []),
            ("sen_beh", "Rendimiento", "¿Qué comportamiento presenta «{nombre}» durante la actividad del equipo?", [], []),
            ("sen_abn", "Diagnóstico", "¿Existe evidencia de lecturas anormales en «{nombre}»?", [], []),
            ("sen_chk", "Diagnóstico", "¿Qué comprobación en solo lectura permite validar el funcionamiento de «{nombre}»?", [], []),
        ],
    },
    "usb_peripheral": {
        "category": "Hardware",
        "subcategory": "Periféricos USB",
        "collectors": ["hardware"],
        "questions": [
            ("up_fn", "Conocimiento", "¿Qué función cumple el periférico «{nombre}»?", [], []),
            ("up_drv", "Compatibilidad", "¿Qué controlador e interfaz USB utiliza «{nombre}»?", [], []),
            ("up_rec", "Diagnóstico", "¿Está correctamente reconocido por Linux?", [], []),
            ("up_deps", "Dependencias", "¿Qué aplicaciones o servicios dependen de «{nombre}»?", [], []),
            ("up_chk", "Diagnóstico", "¿Qué comprobaciones permitirían diagnosticar fallos de conexión en «{nombre}»?", [], []),
        ],
    },
    "net_vpn": {
        "category": "Redes",
        "subcategory": "VPN",
        "collectors": ["networks", "security"],
        "questions": [
            ("vpn_fn", "Conocimiento", "¿Qué función cumple la conexión VPN «{nombre}»?", [], []),
            ("vpn_if", "Redes", "¿Qué interfaces y rutas están asociadas a «{nombre}»?", [], []),
            ("vpn_st", "Diagnóstico", "¿Cuál es el estado actual de «{nombre}»?", [], []),
            ("vpn_deps", "Dependencias", "¿Qué servicios dependen de «{nombre}»?", [], []),
            ("vpn_sec", "Seguridad", "¿Qué riesgos o configuraciones deberían verificarse en «{nombre}»?", [], []),
        ],
    },
    "ai_engine": {
        "category": "Inteligencia artificial",
        "subcategory": "Motores de inferencia",
        "collectors": ["artificial_intelligence", "hardware", "performance"],
        "questions": [
            ("eng_adm", "Conocimiento", "¿Cómo ejecuta y administra «{nombre}» los modelos locales?", ["ai_installed_list"], []),
            ("eng_hw", "Compatibilidad", "¿Qué aceleración de hardware (GPU/CPU) utiliza realmente «{nombre}»?", ["hw_gpu_model"], []),
            ("eng_load", "Rendimiento", "¿Qué modelos tiene cargados y cuáles están disponibles en «{nombre}»?", ["ai_installed_list"], []),
            ("eng_cfg", "Optimización", "¿Qué configuración de «{nombre}» influye en su consumo de VRAM y RAM?", ["ram_avail"], []),
            ("eng_lim", "Diagnóstico", "¿Qué problemas o limitaciones de compatibilidad se han detectado en «{nombre}»?", [], []),
        ],
    },
    "app_multimedia": {
        "category": "Aplicaciones",
        "subcategory": "Aplicaciones multimedia",
        "collectors": ["applications", "hardware", "performance"],
        "questions": [
            ("mm_fmt", "Conocimiento", "¿Qué formatos y funciones multimedia admite «{nombre}»?", ["app_pkg", "app_ver"], []),
            ("mm_hw", "Compatibilidad", "¿Qué aceleración por hardware utiliza «{nombre}»?", ["hw_gpu_model"], []),
            ("mm_deps", "Dependencias", "¿Qué bibliotecas y dispositivos necesita «{nombre}»?", [], []),
            ("mm_res", "Rendimiento", "¿Qué recursos consume «{nombre}» durante su ejecución?", [], []),
            ("mm_opt", "Optimización", "¿Qué configuraciones mejorarían la reproducción o rendimiento de «{nombre}»?", [], []),
        ],
    },
    "file_html": {
        "category": "Archivos",
        "subcategory": "HTML",
        "collectors": ["files", "projects"],
        "questions": [
            ("ht_pg", "Desarrollo de software", "¿Qué página o interfaz representa el documento HTML «{nombre}»?", ["file_path"], []),
            ("ht_sec", "Conocimiento", "¿Qué secciones y componentes visuales define «{nombre}»?", [], []),
            ("ht_ref", "Dependencias", "¿Qué scripts y hojas de estilo necesita «{nombre}»?", [], []),
            ("ht_frm", "Seguridad", "¿Qué formularios o elementos interactivos contiene «{nombre}»?", [], []),
            ("ht_acc", "Optimización", "¿Qué mejoras de accesibilidad, estructura o mantenimiento pueden identificarse en «{nombre}»?", [], []),
        ],
    },
    "file_css": {
        "category": "Archivos",
        "subcategory": "CSS",
        "collectors": ["files", "projects"],
        "questions": [
            ("css_ui", "Desarrollo de software", "¿Qué parte de la interfaz controla la hoja de estilos «{nombre}»?", ["file_path"], []),
            ("css_el", "Conocimiento", "¿Qué componentes y elementos están estilizados en «{nombre}»?", [], []),
            ("css_var", "Desarrollo de software", "¿Qué variables y convenciones de diseño utiliza «{nombre}»?", [], []),
            ("css_rsp", "Compatibilidad", "¿Cómo adapta «{nombre}» la interfaz a distintas pantallas?", [], []),
            ("css_dup", "Optimización", "¿Qué mejoras reducirían duplicidades o conflictos en «{nombre}»?", [], []),
        ],
    },
    "file_service": {
        "category": "Archivos",
        "subcategory": "Servicio systemd",
        "collectors": ["files", "services"],
        "questions": [
            ("us_def", "Conocimiento", "¿Qué servicio define la unidad systemd «{nombre}»?", ["file_path"], []),
            ("us_exec", "Dependencias", "¿Qué programa inicia y qué dependencias declara «{nombre}»?", [], []),
            ("us_boot", "Diagnóstico", "¿Cómo se comporta «{nombre}» durante el arranque o un fallo?", [], []),
            ("us_risk", "Evaluación de riesgos", "¿Qué consecuencias tendría modificar la configuración de «{nombre}»?", [], []),
            ("us_chk", "Diagnóstico", "¿Qué comprobaciones en solo lectura validan el funcionamiento de «{nombre}»?", [], []),
        ],
    },
    "system_overview": {
        "category": "Mi computadora",
        "subcategory": "Equipo completo",
        "collectors": ["performance", "hardware", "incidents", "operating_system"],
        "questions": [
            ("sys_health", "Rendimiento", "¿Cuál es el estado general de CPU, RAM, GPU y disco en «{nombre}» ahora mismo?", ["perf_CPU", "ram_total"], []),
            ("sys_kernel", "Diagnóstico", "¿Hay errores o advertencias recientes en el arranque o kernel de «{nombre}»?", ["inc_none"], []),
            ("sys_updates", "Mantenimiento", "¿Qué actualizaciones del sistema están pendientes y si alguna requiere reinicio?", ["os_updates"], []),
            ("sys_procs", "Rendimiento", "¿Qué servicios o procesos consumen más recursos actualmente?", ["top_ram_procs"], []),
            ("sys_opt", "Optimización", "¿Qué limpiezas seguras o respaldos conviene realizar hoy en este equipo?", ["perf_Libre GiB"], []),
        ],
    },
    "cpu_processor": {
        "category": "Hardware",
        "subcategory": "Procesador",
        "collectors": ["hardware", "performance"],
        "questions": [
            ("cpu_cap", "Conocimiento", "¿Qué capacidades tiene «{nombre}» y para qué cargas de trabajo resulta adecuado?", ["hw_cpu_model", "cpu_cores_phys", "cpu_cores_log"], []),
            ("cpu_load", "Rendimiento", "¿Qué procesos y núcleos están generando el mayor consumo actualmente?", ["perf_CPU", "top_ram_procs"], []),
            ("cpu_bottleneck", "Compatibilidad", "¿Existe evidencia de un cuello de botella entre el procesador, la GPU y la RAM?", ["hw_cpu_model", "hw_gpu_model", "ram_avail"], []),
            ("cpu_thermal", "Diagnóstico", "¿Sus frecuencias y temperaturas son adecuadas para las condiciones actuales?", ["cpu_freq_cur", "cpu_freq_max"], ["temp_k10temp"]),
            ("cpu_opt", "Optimización", "¿Cómo puedo mejorar su rendimiento sin comprometer la estabilidad?", ["cpu_freq_cur", "perf_CPU"], []),
        ],
    },
    "gpu_graphics": {
        "category": "Hardware",
        "subcategory": "GPU",
        "collectors": ["hardware", "performance", "artificial_intelligence"],
        "questions": [
            ("gpu_ai_models", "Compatibilidad", "¿Qué modelos de IA puedo ejecutar con «{nombre}» y su VRAM disponible?", ["hw_gpu_model", "ram_avail"], ["ai_installed_list"]),
            ("gpu_accel", "Diagnóstico", "¿Está funcionando correctamente su aceleración gráfica y de cómputo?", ["hw_gpu_model"], ["hw_gpu_driver"]),
            ("gpu_usage", "Rendimiento", "¿Qué aplicaciones o procesos utilizan los recursos de «{nombre}»?", ["perf_GPU", "perf_VRAM"], []),
            ("gpu_tech", "Conocimiento", "¿Qué tecnologías de aceleración (ROCm, CUDA, Vulkan) son compatibles con su controlador?", ["hw_gpu_model"], ["hw_gpu_driver"]),
            ("gpu_opt", "Optimización", "¿Qué optimizaciones serían apropiadas en «{nombre}» para IA, desarrollo o videojuegos?", ["perf_VRAM", "perf_GPU"], []),
        ],
    },
    "ram_memory": {
        "category": "Hardware",
        "subcategory": "Memoria RAM",
        "collectors": ["hardware", "performance"],
        "questions": [
            ("ram_why", "Conocimiento", "¿Por qué mi computadora utiliza esta cantidad de memoria RAM?", ["ram_total", "ram_avail", "ram_cached"], []),
            ("ram_procs", "Rendimiento", "¿Qué procesos y aplicaciones consumen más memoria?", ["top_ram_procs", "ram_used_pct"], []),
            ("ram_fit", "Compatibilidad", "¿Es suficiente la memoria disponible para mis proyectos y modelos de IA?", ["ram_avail", "ram_total"], []),
            ("ram_swap", "Diagnóstico", "¿Qué relación existe entre el uso de RAM, caché y swap?", ["ram_cached", "swap_total", "swap_used"], []),
            ("ram_opt", "Optimización", "¿Qué mejoras seguras podrían reducir la presión de memoria?", ["ram_avail", "swap_used"], []),
        ],
    },
    "motherboard": {
        "category": "Hardware",
        "subcategory": "Placa madre",
        "collectors": ["hardware"],
        "questions": [
            ("mb_specs", "Conocimiento", "¿Qué características y posibilidades de expansión tiene «{nombre}»?", ["hw_board"], []),
            ("mb_compat", "Compatibilidad", "¿Qué procesadores y memorias son compatibles según la información verificable?", ["hw_board", "hw_cpu_model", "ram_total"], []),
            ("mb_fw", "Mantenimiento", "¿Qué versión de BIOS o UEFI utiliza «{nombre}»?", ["hw_board"], []),
            ("mb_devs", "Dependencias", "¿Qué dispositivos y tecnologías están conectados a «{nombre}»?", ["hw_board", "hw_gpu_model"], []),
            ("mb_upg", "Optimización", "¿Qué mejoras de hardware podrían aprovechar su capacidad?", ["hw_board"], []),
        ],
    },
    "storage_nvme": {
        "category": "Almacenamiento",
        "subcategory": "NVMe",
        "collectors": ["storage", "incidents"],
        "questions": [
            ("nvme_specs", "Conocimiento", "¿Qué capacidades y características tiene la unidad NVMe «{nombre}»?", [], []),
            ("nvme_parts", "Dependencias", "¿Qué particiones, sistemas de archivos y aplicaciones dependen de «{nombre}»?", [], []),
            ("nvme_health", "Diagnóstico", "¿Existe evidencia de desgaste, temperatura elevada o errores I/O en «{nombre}»?", [], []),
            ("nvme_speed", "Rendimiento", "¿Qué factores podrían limitar la velocidad de «{nombre}»?", [], []),
            ("nvme_backup", "Mantenimiento", "¿Qué mantenimiento y estrategias de respaldo son apropiados para «{nombre}»?", [], []),
        ],
    },
    "storage_ssd": {
        "category": "Almacenamiento",
        "subcategory": "SSD",
        "collectors": ["storage", "incidents"],
        "questions": [
            ("ssd_life", "Diagnóstico", "¿Qué vida útil y estado de funcionamiento puede verificarse en «{nombre}»?", [], []),
            ("ssd_data", "Dependencias", "¿Qué información y sistemas están almacenados en «{nombre}»?", [], []),
            ("ssd_trim", "Optimización", "¿Está disponible o activo el soporte TRIM en «{nombre}»?", [], []),
            ("ssd_err", "Diagnóstico", "¿Qué errores o indicadores de desgaste requieren revisión en «{nombre}»?", [], []),
            ("ssd_work", "Casos de uso", "¿Qué cargas de trabajo son apropiadas para «{nombre}»?", [], []),
        ],
    },
    "storage_hdd": {
        "category": "Almacenamiento",
        "subcategory": "HDD",
        "collectors": ["storage", "incidents"],
        "questions": [
            ("hdd_specs", "Conocimiento", "¿Qué capacidad y características tiene el disco mecánico «{nombre}»?", [], []),
            ("hdd_smart", "Diagnóstico", "¿Existen errores SMART, sectores problemáticos o problemas de lectura en «{nombre}»?", [], []),
            ("hdd_perf", "Rendimiento", "¿Qué rendimiento puede esperarse de su tecnología de almacenamiento?", [], []),
            ("hdd_role", "Casos de uso", "¿Para qué tareas es más adecuado «{nombre}» respecto a mis unidades SSD/NVMe?", [], []),
            ("hdd_backup", "Seguridad", "¿Qué precauciones de respaldo y mantenimiento debería considerar en «{nombre}»?", [], []),
        ],
    },
    "storage_usb": {
        "category": "Almacenamiento",
        "subcategory": "Dispositivos USB",
        "collectors": ["storage", "incidents"],
        "questions": [
            ("usb_fn", "Conocimiento", "¿Qué función cumple el dispositivo USB «{nombre}» y cuál es su capacidad?", [], []),
            ("usb_drv", "Compatibilidad", "¿Qué controlador e interfaz de conexión utiliza «{nombre}»?", [], []),
            ("usb_state", "Diagnóstico", "¿Está correctamente reconocido y montado en Linux o hubo desconexiones recientes?", [], []),
            ("usb_deps", "Dependencias", "¿Qué aplicaciones o proyectos utilizan «{nombre}»?", [], []),
            ("usb_check", "Seguridad", "¿Cómo comprobar su integridad en solo lectura antes de desconectarlo?", [], []),
        ],
    },
    "os_linux": {
        "category": "Sistema operativo",
        "subcategory": "Núcleo y entorno Linux",
        "collectors": ["operating_system", "incidents", "performance"],
        "questions": [
            ("os_info", "Conocimiento", "¿Qué características tiene esta distribución y kernel en «{nombre}»?", ["os_release"], []),
            ("os_compat", "Compatibilidad", "¿Qué ventajas y limitaciones presenta para mis aplicaciones e IA local?", ["os_release"], []),
            ("os_arch", "Dependencias", "¿Qué componentes y servicios forman su arquitectura base?", ["os_release"], []),
            ("os_upd", "Mantenimiento", "¿Existe alguna actualización pendiente en el sistema?", ["os_updates"], []),
            ("os_stab", "Seguridad", "¿Qué mantenimiento es recomendable para conservar la estabilidad del sistema?", ["os_updates"], []),
        ],
    },
    "ai_llm": {
        "category": "Inteligencia artificial",
        "subcategory": "Modelos locales",
        "collectors": ["artificial_intelligence", "hardware", "performance"],
        "questions": [
            ("llm_use", "Casos de uso", "¿Para qué tareas y casos de uso es adecuado «{nombre}»?", ["ai_model_name"], []),
            ("llm_req", "Compatibilidad", "¿Qué recursos requiere «{nombre}» considerando su cuantización y tamaño?", ["ai_params", "ai_quant", "ai_size"], []),
            ("llm_fit", "Compatibilidad", "¿Es compatible «{nombre}» con mi GPU y memoria disponibles?", ["hw_gpu_model", "ram_avail"], []),
            ("llm_cmp", "Conocimiento", "¿Qué diferencias presenta «{nombre}» respecto a otros modelos instalados?", ["ai_installed_list"], []),
            ("llm_int", "Desarrollo de software", "¿Cómo podría integrar «{nombre}» en mis proyectos?", ["ai_engine"], []),
        ],
    },
    "ai_coder": {
        "category": "Inteligencia artificial",
        "subcategory": "Modelos de programación",
        "collectors": ["artificial_intelligence", "hardware", "performance"],
        "questions": [
            ("coder_cap", "Casos de uso", "¿Qué capacidades de programación tiene «{nombre}»?", ["ai_model_name"], []),
            ("coder_lang", "Desarrollo de software", "¿Qué lenguajes y tareas de desarrollo puede atender según su tamaño y familia?", ["ai_params", "ai_quant"], []),
            ("coder_res", "Compatibilidad", "¿Qué recursos necesita «{nombre}» para analizar proyectos locales?", ["ram_avail", "ai_size"], []),
            ("coder_cmp", "Conocimiento", "¿Cómo se compara «{nombre}» con mis otros modelos instalados?", ["ai_installed_list"], []),
            ("coder_flow", "Optimización", "¿Cómo podría utilizar «{nombre}» para generar, revisar o documentar código?", ["ai_engine"], []),
        ],
    },
    "ai_external": {
        "category": "Inteligencia artificial",
        "subcategory": "Proveedores externos",
        "collectors": ["artificial_intelligence"],
        "questions": [
            ("ext_cap", "Conocimiento", "¿Qué capacidades ofrece el proveedor «{nombre}»?", [], []),
            ("ext_mod", "Compatibilidad", "¿Qué modelos están disponibles según la configuración verificada?", [], []),
            ("ext_auth", "Seguridad", "¿Qué requisitos de conexión y autenticación tiene sin exponer mis credenciales?", [], []),
            ("ext_priv", "Seguridad", "¿Qué información contextual se transmite fuera de mi computadora al usarlo?", [], []),
            ("ext_when", "Casos de uso", "¿Para qué tareas conviene usar «{nombre}» frente a un modelo local?", [], []),
        ],
    },
    "net_ethernet": {
        "category": "Redes",
        "subcategory": "Ethernet / Física",
        "collectors": ["networks", "security", "incidents"],
        "questions": [
            ("eth_specs", "Conocimiento", "¿Qué características y controlador tiene la interfaz Ethernet «{nombre}»?", [], []),
            ("eth_speed", "Rendimiento", "¿A qué velocidad está negociando la conexión «{nombre}»?", [], []),
            ("eth_apps", "Dependencias", "¿Qué aplicaciones y servicios utilizan «{nombre}» según las evidencias?", [], []),
            ("eth_err", "Diagnóstico", "¿Existen errores de transmisión o conectividad registrados en «{nombre}»?", [], []),
            ("eth_opt", "Optimización", "¿Qué configuraciones podrían mejorar la estabilidad de «{nombre}»?", [], []),
        ],
    },
    "net_wifi": {
        "category": "Redes",
        "subcategory": "Inalámbrica (Wi-Fi)",
        "collectors": ["networks", "incidents"],
        "questions": [
            ("wifi_cap", "Conocimiento", "¿Qué capacidades y estándares inalámbricos admite «{nombre}»?", [], []),
            ("wifi_state", "Diagnóstico", "¿Cuál es el estado de conexión de «{nombre}» sin exponer nombres de redes privadas?", [], []),
            ("wifi_drv", "Compatibilidad", "¿Qué controlador utiliza «{nombre}» en Linux?", [], []),
            ("wifi_stab", "Rendimiento", "¿Existe evidencia de problemas de estabilidad o latencia en «{nombre}»?", [], []),
            ("wifi_opt", "Optimización", "¿Qué configuraciones podrían mejorar el rendimiento de «{nombre}»?", [], []),
        ],
    },
    "sec_firewall": {
        "category": "Seguridad",
        "subcategory": "Firewall",
        "collectors": ["security", "networks"],
        "questions": [
            ("fw_rules", "Seguridad", "¿Qué conexiones permite o restringe el firewall «{nombre}»?", [], []),
            ("fw_ports", "Seguridad", "¿Qué servicios pueden encontrarse expuestos según las reglas verificadas?", [], []),
            ("fw_rev", "Mantenimiento", "¿Qué reglas requieren revisión en «{nombre}»?", [], []),
            ("fw_risk", "Evaluación de riesgos", "¿Qué consecuencias tendría modificar o desactivar «{nombre}»?", [], []),
            ("fw_check", "Diagnóstico", "¿Cómo comprobar su configuración en modo solo lectura sin privilegios automáticos?", [], []),
        ],
    },
    "sec_general": {
        "category": "Seguridad",
        "subcategory": "Permisos",
        "collectors": ["security", "incidents"],
        "questions": [
            ("sec_fn", "Conocimiento", "¿Qué función de protección cumple «{nombre}»?", ["sec_items"], []),
            ("sec_state", "Seguridad", "¿Cuál es su estado comprobado frente a instalado vs activo?", ["sec_risk", "sec_prot"], []),
            ("sec_deps", "Dependencias", "¿Qué servicios o recursos dependen de «{nombre}»?", [], []),
            ("sec_risk", "Evaluación de riesgos", "¿Qué riesgos existen si se altera o desactiva «{nombre}»?", ["sec_verif"], []),
            ("sec_chk", "Diagnóstico", "¿Qué comprobación en solo lectura valida su estado actual?", [], []),
        ],
    },
    "app_browser": {
        "category": "Aplicaciones",
        "subcategory": "Navegadores",
        "collectors": ["applications", "performance", "incidents"],
        "questions": [
            ("br_cap", "Conocimiento", "¿Qué capacidades, versión y paquete propietario tiene «{nombre}»?", ["app_pkg", "app_ver"], []),
            ("br_res", "Rendimiento", "¿Qué procesos de «{nombre}» consumen más RAM o CPU?", ["top_ram_procs"], []),
            ("br_ext", "Seguridad", "¿Qué componentes técnicos usa sin leer cookies, historial ni sesiones?", [], []),
            ("br_opt", "Optimización", "¿Qué configuraciones mejorarían el rendimiento o seguridad de «{nombre}»?", [], []),
            ("br_risk", "Evaluación de riesgos", "¿Qué impacto tendría actualizar o desinstalar «{nombre}»?", ["app_upd"], []),
        ],
    },
    "app_editor": {
        "category": "Aplicaciones",
        "subcategory": "Editores",
        "collectors": ["applications", "projects"],
        "questions": [
            ("ed_lang", "Desarrollo de software", "¿Qué lenguajes y herramientas de desarrollo admite «{nombre}»?", ["app_pkg", "app_ver"], []),
            ("ed_proj", "Dependencias", "¿Qué proyectos locales están relacionados con «{nombre}»?", [], []),
            ("ed_deps", "Dependencias", "¿Qué dependencias y recursos utiliza «{nombre}»?", [], []),
            ("ed_upd", "Mantenimiento", "¿Tiene «{nombre}» alguna actualización o incidente reciente?", ["app_upd"], []),
            ("ed_flow", "Optimización", "¿Cómo optimizar mi flujo de desarrollo con «{nombre}»?", [], []),
        ],
    },
    "app_general": {
        "category": "Aplicaciones",
        "subcategory": "Aplicación general",
        "collectors": ["applications", "security", "incidents"],
        "questions": [
            ("app_fn", "Conocimiento", "¿Qué función cumple «{nombre}», qué paquete la instaló y cuál es su versión?", ["app_pkg", "app_ver"], []),
            ("app_deps", "Dependencias", "¿Qué programas, servicios o proyectos dependen de «{nombre}»?", ["rel_parents", "rel_children"], []),
            ("app_upd", "Mantenimiento", "¿Existe alguna actualización disponible o incidente reciente para «{nombre}»?", ["app_upd"], []),
            ("app_risk", "Evaluación de riesgos", "¿Qué riesgos tendría desinstalar «{nombre}» según su simulación APT?", ["sec_risk", "sec_verif"], []),
            ("app_chk", "Diagnóstico", "¿Qué comprobación en solo lectura verifica que «{nombre}» opera bien?", [], []),
        ],
    },
    "service_systemd": {
        "category": "Servicios",
        "subcategory": "Unidad systemd",
        "collectors": ["services", "incidents", "security"],
        "questions": [
            ("svc_fn", "Conocimiento", "¿Qué función cumple el servicio «{nombre}»?", [], []),
            ("svc_deps", "Dependencias", "¿Qué aplicaciones y componentes dependen de «{nombre}»?", ["rel_parents", "rel_children"], []),
            ("svc_state", "Diagnóstico", "¿Por qué «{nombre}» se encuentra activo, detenido o deshabilitado?", [], []),
            ("svc_stop", "Evaluación de riesgos", "¿Qué consecuencias tendría reiniciar o detener «{nombre}»?", ["sec_risk"], []),
            ("svc_err", "Diagnóstico", "¿Qué errores o condiciones anormales se han registrado para «{nombre}»?", ["inc_none"], []),
        ],
    },
    "docker_container": {
        "category": "Docker",
        "subcategory": "Contenedor / Imagen",
        "collectors": ["containers", "networks", "security"],
        "questions": [
            ("dk_fn", "Conocimiento", "¿Qué aplicación ejecuta o contiene «{nombre}» en Docker?", ["docker_list"], []),
            ("dk_deps", "Dependencias", "¿Qué imagen, redes, puertos y volúmenes tiene asociados?", [], []),
            ("dk_res", "Rendimiento", "¿Qué recursos está consumiendo «{nombre}»?", [], []),
            ("dk_stop", "Evaluación de riesgos", "¿Qué consecuencias tendría detener o eliminar «{nombre}»?", [], []),
            ("dk_sec", "Seguridad", "¿Existen problemas de configuración o permisos en «{nombre}»?", [], []),
        ],
    },
    "project_software": {
        "category": "Proyectos",
        "subcategory": "Proyecto de software",
        "collectors": ["projects", "incidents", "applications"],
        "questions": [
            ("prj_arch", "Desarrollo de software", "¿Cuál es la arquitectura y propósito de «{nombre}»?", ["proj_tasks_done", "proj_tasks_pend"], []),
            ("prj_tech", "Dependencias", "¿Qué tecnologías, módulos, servicios o modelos de IA utiliza «{nombre}»?", ["rel_children"], []),
            ("prj_prog", "Mantenimiento", "¿Cuál es su avance real según las tareas y evidencias registradas?", ["proj_tasks_done", "proj_tasks_pend"], []),
            ("prj_err", "Diagnóstico", "¿Qué problemas técnicos, incidentes o riesgos existen en «{nombre}»?", ["inc_none"], []),
            ("prj_imp", "Optimización", "¿Qué mejoras aumentarían la calidad y mantenibilidad de «{nombre}»?", [], []),
        ],
    },
    "file_python": {
        "category": "Archivos",
        "subcategory": "Python",
        "collectors": ["files", "projects"],
        "questions": [
            ("py_fn", "Desarrollo de software", "¿Qué función cumple el módulo Python «{nombre}» dentro del proyecto?", ["file_path", "file_size"], []),
            ("py_imp", "Dependencias", "¿Qué módulos y bibliotecas importa «{nombre}»?", [], []),
            ("py_def", "Conocimiento", "¿Qué funciones, clases y puntos de entrada contiene «{nombre}»?", [], []),
            ("py_risk", "Evaluación de riesgos", "¿Qué componentes podrían verse afectados si modifico «{nombre}»?", [], []),
            ("py_opt", "Optimización", "¿Qué mejoras de arquitectura, seguridad o mantenimiento pueden identificarse en «{nombre}»?", [], []),
        ],
    },
    "file_javascript": {
        "category": "Archivos",
        "subcategory": "JavaScript",
        "collectors": ["files", "projects"],
        "questions": [
            ("js_fn", "Desarrollo de software", "¿Qué función cumple el módulo «{nombre}» dentro de la aplicación?", ["file_path"], []),
            ("js_imp", "Dependencias", "¿Qué dependencias, importaciones y exportaciones utiliza «{nombre}»?", [], []),
            ("js_ctx", "Conocimiento", "¿Está relacionado con la interfaz DOM, el backend o la lógica de negocio?", [], []),
            ("js_risk", "Evaluación de riesgos", "¿Qué componentes podrían verse afectados por una modificación en «{nombre}»?", [], []),
            ("js_opt", "Optimización", "¿Cómo podría mejorarse el rendimiento, seguridad u organización de «{nombre}»?", [], []),
        ],
    },
    "file_shell": {
        "category": "Archivos",
        "subcategory": "Shell",
        "collectors": ["files"],
        "questions": [
            ("sh_fn", "Conocimiento", "¿Qué proceso automatiza el script «{nombre}»?", ["file_path"], []),
            ("sh_deps", "Dependencias", "¿Qué intérprete, programas y dependencias necesita «{nombre}»?", [], []),
            ("sh_ops", "Seguridad", "¿Qué operaciones puede realizar sobre archivos o servicios sin ejecutarlo?", [], []),
            ("sh_risk", "Evaluación de riesgos", "¿Qué riesgos y precauciones deben considerarse antes de ejecutar «{nombre}»?", [], []),
            ("sh_opt", "Optimización", "¿Cómo mejorar el manejo de errores, seguridad y portabilidad de «{nombre}»?", [], []),
        ],
    },
    "file_sqlite": {
        "category": "Archivos",
        "subcategory": "SQLite",
        "collectors": ["files"],
        "questions": [
            ("sq_fn", "Conocimiento", "¿Qué función cumple la base de datos SQLite «{nombre}»?", ["file_path", "file_size"], []),
            ("sq_sch", "Desarrollo de software", "¿Cómo está organizada su estructura de tablas e índices?", [], []),
            ("sq_deps", "Dependencias", "¿Qué aplicaciones y servicios dependen de «{nombre}»?", [], []),
            ("sq_bak", "Seguridad", "¿Qué estrategias de respaldo y recuperación son apropiadas para «{nombre}»?", [], []),
            ("sq_opt", "Optimización", "¿Qué oportunidades de optimización estructural o integridad pueden identificarse?", [], []),
        ],
    },
    "file_config": {
        "category": "Archivos",
        "subcategory": "Configuraciones",
        "collectors": ["files"],
        "questions": [
            ("cfg_app", "Conocimiento", "¿Qué aplicación o servicio utiliza la configuración «{nombre}»?", ["file_path"], []),
            ("cfg_keys", "Desarrollo de software", "¿Qué secciones y claves principales controla «{nombre}»?", [], []),
            ("cfg_risk", "Evaluación de riesgos", "¿Qué consecuencias tendría modificar «{nombre}»?", [], []),
            ("cfg_sec", "Seguridad", "¿Qué configuraciones sensibles o dependencias deben verificarse en «{nombre}»?", [], []),
            ("cfg_val", "Mantenimiento", "¿Cómo puede validarse y respaldarse correctamente «{nombre}»?", [], []),
        ],
    },
    "file_document": {
        "category": "Archivos",
        "subcategory": "Documentos",
        "collectors": ["files"],
        "questions": [
            ("doc_fn", "Conocimiento", "¿Qué función tiene el documento «{nombre}» dentro del proyecto?", ["file_path", "file_size"], []),
            ("doc_type", "Conocimiento", "¿Existe evidencia estructural de que sea documentación técnica o guía?", [], []),
            ("doc_rel", "Dependencias", "¿Qué archivos o componentes están relacionados con «{nombre}»?", [], []),
            ("doc_imp", "Mantenimiento", "¿Qué importancia tiene para comprender o mantener el proyecto?", [], []),
            ("doc_more", "Conocimiento", "¿Qué información adicional sería necesaria para conocer su contenido?", [], []),
        ],
    },
    "file_log": {
        "category": "Archivos",
        "subcategory": "Registros de eventos",
        "collectors": ["files", "incidents"],
        "questions": [
            ("log_src", "Diagnóstico", "¿Qué aplicación o servicio genera el registro «{nombre}»?", ["file_path", "file_size"], []),
            ("log_sev", "Diagnóstico", "¿Qué tipos de errores o advertencias se han identificado en la muestra?", [], []),
            ("log_rec", "Diagnóstico", "¿Existen patrones recurrentes en «{nombre}»?", [], []),
            ("log_inv", "Solución de errores", "¿Qué comprobaciones permiten investigar la causa raíz?", [], []),
            ("log_rot", "Mantenimiento", "¿Cómo debería gestionarse o archivarse «{nombre}»?", [], []),
        ],
    },
    "file_executable": {
        "category": "Archivos",
        "subcategory": "Ejecutables",
        "collectors": ["files"],
        "questions": [
            ("exe_fn", "Conocimiento", "¿Qué función cumple el ejecutable o paquete «{nombre}»?", ["file_path", "file_size"], []),
            ("exe_fmt", "Compatibilidad", "¿Qué formato, arquitectura y permisos utiliza «{nombre}»?", [], []),
            ("exe_deps", "Dependencias", "¿Qué paquetes o bibliotecas están relacionados con «{nombre}»?", [], []),
            ("exe_risk", "Evaluación de riesgos", "¿Qué consecuencias tendría instalar, modificar o eliminar «{nombre}»?", [], []),
            ("exe_int", "Seguridad", "¿Cómo verificar la procedencia e integridad de «{nombre}» sin ejecutarlo?", [], []),
        ],
    },
    "file_directory": {
        "category": "Archivos",
        "subcategory": "Directorios",
        "collectors": ["files"],
        "questions": [
            ("dir_fn", "Conocimiento", "¿Qué función cumple la carpeta «{nombre}»?", ["file_path"], []),
            ("dir_types", "Conocimiento", "¿Qué tipos de archivos y subcarpetas contiene «{nombre}»?", [], []),
            ("dir_assoc", "Dependencias", "¿Está asociada con algún proyecto, aplicación o servicio?", [], []),
            ("dir_rel", "Dependencias", "¿Qué relaciones tiene «{nombre}» con otras carpetas del sistema?", [], []),
            ("dir_risk", "Evaluación de riesgos", "¿Qué riesgos deben considerarse antes de reorganizar o eliminar «{nombre}»?", [], []),
        ],
    },
    "provisional_unknown": {
        "category": "Desconocido",
        "subcategory": "Clasificación provisional",
        "collectors": ["applications", "incidents"],
        "questions": [
            ("unk_id", "Conocimiento", "La clasificación de «{nombre}» es provisional. ¿Qué comprobaciones de solo lectura identifican su función real?", [], []),
            ("unk_pkg", "Dependencias", "¿Pertenece «{nombre}» a algún paquete, servicio o proyecto registrado?", [], []),
            ("unk_err", "Diagnóstico", "¿Existen incidentes o registros recientes vinculados a «{nombre}»?", [], []),
            ("unk_risk", "Evaluación de riesgos", "Antes de modificar o eliminar «{nombre}», ¿qué evidencias faltan por verificar?", [], []),
            ("unk_doc", "Mantenimiento", "¿Qué información adicional convendría documentar en la ficha de «{nombre}»?", [], []),
        ],
    },
}


def select_profile_id(cls: dict[str, Any], meta: dict[str, Any], n: dict[str, Any] | None) -> str:
    cat = cls.get("category", "")
    sub = cls.get("subcategory", "")
    lvl = cls.get("navigation_level", "")

    if lvl == "mi_computadora":
        return "system_overview"
    if lvl == "categoria":
        return {
            "Hardware": "cat_hardware",
            "Almacenamiento": "cat_storage",
            "Redes": "cat_networks",
            "Seguridad": "cat_security",
        }.get(cat, "provisional_unknown")
    if cls.get("provisional") and cat == "Desconocido":
        return "provisional_unknown"
    if cat == "Hardware":
        if sub == "Procesador":
            return "cpu_processor"
        if sub == "GPU":
            return "gpu_graphics"
        if sub == "Memoria RAM":
            return "ram_memory"
        if sub == "Placa madre":
            return "motherboard"
        if sub == "Sensores":
            return "sensor_hardware"
        if sub == "Periféricos USB":
            return "usb_peripheral"
        return "provisional_unknown"
    if cat == "Almacenamiento":
        if sub == "NVMe":
            return "storage_nvme"
        if sub == "SSD":
            return "storage_ssd"
        if sub == "Dispositivos USB":
            return "storage_usb"
        return "storage_hdd"
    if cat == "Sistema operativo":
        return "os_linux"
    if cat == "Inteligencia artificial":
        if sub == "Motores de inferencia":
            return "ai_engine"
        if sub == "Modelos de programación":
            return "ai_coder"
        if sub == "Proveedores externos":
            return "ai_external"
        return "ai_llm"
    if cat == "Redes":
        if sub == "VPN":
            return "net_vpn"
        return "net_wifi" if "Wi-Fi" in sub or "Inalámbrica" in sub else "net_ethernet"
    if cat == "Seguridad":
        return "sec_firewall" if sub == "Firewall" else "sec_general"
    if cat == "Aplicaciones":
        if sub == "Navegadores":
            return "app_browser"
        if sub == "Editores":
            return "app_editor"
        if sub == "Aplicaciones multimedia":
            return "app_multimedia"
        return "app_general"
    if cat == "Servicios":
        return "service_systemd"
    if cat == "Docker":
        return "docker_container"
    if cat == "Proyectos":
        return "project_software"
    if cat == "Archivos":
        return {
            "Python": "file_python",
            "JavaScript": "file_javascript",
            "HTML": "file_html",
            "CSS": "file_css",
            "Servicio systemd": "file_service",
            "Shell": "file_shell",
            "SQLite": "file_sqlite",
            "Configuraciones": "file_config",
            "JSON": "file_config",
            "Documentos": "file_document",
            "Registros de eventos": "file_log",
            "Ejecutables": "file_executable",
            "Directorios": "file_directory",
        }.get(sub, "file_document")
    return "provisional_unknown"
