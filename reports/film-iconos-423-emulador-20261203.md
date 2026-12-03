# Film y PP 4.23: prueba en emulador (03-12-2026)

**Resultado: prueba en emulador aprobada para arranque, menú y fotografía; observación visual del usuario favorable.** La prueba se hizo en la máquina completa, con la WBI sellada en el PC. La observación visual fue comunicada por el usuario: «se veía bien, no crasheó creo». No se registró la secuencia exacta de controles ni una comprobación independiente del cambio de icono de cada look.

- Paquete 4.23 de prueba, SHA-256 del `firmware.tar`: `be6e233a2543c719d6025de092e18adba26b3ef89d451bb0fef1d1eda20bc140`.
- El `nflasha3` del paquete coincide con el candidato 4.22 que corrige el solape PP/Film. El `nflasha15` coincide con el candidato 4.21 de iconos C8 corregidos. El archivo de imágenes generado conserva los datos originales de los 90 registros C8.
- La escalera BIS terminó con `sellada: true` y la WBI1 reanudó. La autoprueba informó `menu_abre`, `menu_cierra`, `foto_en_sd` y `PASS` en verdadero; generó `DCIM/10040101/DSC03046.JPG`.
- Las seis pruebas de `tests/test_g111_film_gui.py` pasaron con el arreglo C8 local. El código de ese arreglo permanece sin commit en el árbol donde se construyó el paquete.
- El usuario inspeccionó la interfaz en el emulador y comunicó que se veía bien y creía que no había fallado. El proceso QEMU seguía activo después; su registro indicaba apagado en espera.

La prueba del cambio de iconos al elegir looks y la secuencia PP1→PP2 no quedaron registradas de forma independiente en esta ejecución. Falta validar el comportamiento en cámara. El paquete y las salidas de ejecución son locales y no forman parte de este commit.
