# CFW 4.27 y 4.29 en la máquina completa

8 de diciembre de 2026. Pruebas locales con QEMU y Unicorn.

## Identidad y resultados

- El `.dat` 4.27 tiene SHA-256 `e3ffc5caddd8cd283f6fd81cceae176a57cc913920410058ce79c56c67ed5413`. Al extraerlo, el tar coincide byte a byte con `build/cfw427/firmware.tar` y `build/cfw425/firmware.tar` del worktree `camara-integrado` (`e2c1de45…ffe065`).
- La NAND sellada anterior comparte las 91 huellas comprobadas de `nflasha3` y `nflasha15` con el tar 4.27. En el QEMU anterior llegó a la vista de disparo y abrió y cerró Fn tres veces, con cero `power-on` nuevos y cero líneas de assert, panic u `osd_pin send failed`.
- La inyección directa de ese tar en el QEMU actualizado (pila hasta 201) se detuvo antes de la primera reanudación BIS. La última línea del núcleo fue `Suspending console(s)`. El submicro recibió factor 39 con siguiente estado `0x20`; la escalera quedó sin sellar (`corte: atasco`).
- La prueba por USB de 4.27 llegó al 25 % antes de que QEMU recibiera `SIGTERM`; el cliente registró `Device detached`. En paralelo, el guion del QEMU anterior no localizó la fila PP al recorrer pestañas. Las capturas muestran que durante el supuesto barrido de páginas también cambiaba de pestaña. Esa corrida terminó con la misma señal y dejó sin veredicto las selecciones.

## Arnés y térmica

`aceptar.py NAND CARPETA` arrancaba siempre la maestra de la cámara en uso. Ahora copia la NAND indicada y usa la copia en QEMU. La regresión exige que llegue el contenido elegido y que las escrituras del invitado queden en su copia. El informe lee el factor térmico `0x13` del anillo boottime. El factor `0x1d` por sí solo corresponde al apagado y no identifica su causa.

En los controles archivados de D-05 el código de caja 655 deja la cámara emulada operativa. Con código 300 se reproduce la cadena `0x13 → 0x1d → SUS_ERROR`. La pila hasta 201 toma 656 cuentas para el canal ADC del imager, medido en RAM de la cámara a 29,65 °C. La WBI sellada en el PC necesita validación física de reanudación antes de usarla en un paquete de entrega.

## Candidata 4.29

Integra Silent, Film/PP, Extra Fine, High ISO NR, Focus Bracket con motor de serie, Min.SS e iconos sustituidos en su sitio. Conserva la vía BIS del 4.27 para que el equipo que la instale fabrique su WBI. Se eligió el juego de funciones del 4.28 entregado como base de la receta.

El paquete de ensayo tiene SHA-256 `773c09458c679964bab97d6bba6195e0077c55792821fdb13e42de4d3a8b29b3`. Pasó las 40 comprobaciones del verificador, incluida la igualdad del tar extraído del DAT y la reconstrucción independiente de los archivos de `/usr`. Los resultados, trazas y artefactos locales se guardan en `work/emu-fidelidad/build/auditoria-427.kzCjxi/`. La provisión de la candidata se detuvo para dejar libres los recursos del emulador durante el trabajo externo.

Pruebas de regresión de Film, Min.SS, Focus Bracket y menú del candidato (64 pasaron y 1 omitida). Pruebas de orden, procedencia de la NAND y térmica (20 pasaron en el worktree aislado). La aceptación integral queda abierta hasta comprobar cambios de selección y efecto en modo A, capturas de la serie y reanudación en el equipo físico.
