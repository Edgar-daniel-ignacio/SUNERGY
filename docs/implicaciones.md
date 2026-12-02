# Implicaciones

> Registro de lo que **realmente** cambió al sanear el código, escrito **después** del filtro.
> Se rellena al cerrar cada módulo, nunca antes: escribir la justificación antes de auditar
> contamina al auditor.
>
> Un módulo rechazado no deja entrada aquí.

## Formato

```
## <ID> — <título en una línea>

- **Qué se encontró.** El comportamiento del legacy, con su fichero:línea o su captura.
- **Qué se hizo.** Reproducido, corregido o separado. Nunca "mejorado" sin decirlo.
- **Qué implica.** A quién afecta, qué números cambian y cuáles no.
- **Qué queda para la Parte II.** Lo que pertenece a la corrección física o matemática.
- **Evidencia.** Test, captura o comparación que lo demuestra.
```

## Reglas

- Una entrada por defecto tocado o por decisión que cambie comportamiento.
- Si el defecto se **reproduce** para mantener paridad, se dice explícitamente.
- Si se **corrige**, se dice por qué no rompe la comparación del caso MVP.
- Sin cifras inventadas: si no se midió, no se escribe.

---

<!-- Las entradas empiezan aquí al cerrar el Módulo B1. -->
