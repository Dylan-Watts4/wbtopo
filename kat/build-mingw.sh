#!/bin/sh
# MinGW cross or native build. Produces kat_compute.exe and kat_memory.exe.
set -eu
cd "$(dirname "$0")"
: "${CC:=x86_64-w64-mingw32-gcc}"
$CC -O2 -std=c11 -Wall -Wextra -Werror -o kat_compute.exe kat.c
cp -f kat_compute.exe kat_memory.exe
