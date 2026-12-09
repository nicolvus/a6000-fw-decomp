set pagination off
set confirm off
set architecture arm
target remote 127.0.0.1:PUERTO
break *0x437b061c
commands
silent
printf "ENTRA r0=%x r1=%x tv_in=%x base=%x\n", $r0, $r1, *(unsigned short*)($r2+0x1a), *(unsigned short*)($r2+0x1c)
set $r1 = $r1 + LUZ
continue
end
break *0x43fb8720
commands
silent
printf "CUEVA0 r0=%x r2=%x r6=%x r7=%x 3a=%x sp4=%x sp28=%x\n", $r0, $r2, $r6, $r7, *(unsigned short*)($sl+0x3a), *(int*)($sp+4), *(int*)($sp+0x28)
continue
end
break *0x43fb874e
commands
silent
printf "CUEVA r4=%x r5=%x r0=%x\n", $r4, $r5, $r0
continue
end
break *0x437b0758
commands
silent
printf "SUELO r3=%x r7=%x r6=%x r2=%x v10=%x 4c=%x 4e=%x\n", $r3, $r7, $r6, $r2, *(int*)($sp+0x10), *(unsigned short*)($sl+0x4c), *(unsigned short*)($sl+0x4e)
continue
end
break *0x437b07e2
commands
silent
printf "SALE tv=%x iso_ax=%x r8=%x\n", $r7, $r3, $r8
delete
detach
quit
end
continue
