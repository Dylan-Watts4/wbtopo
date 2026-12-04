#!/bin/sh
# Native build (gcc or clang). Produces kat_compute and kat_memory.
set -eu
cd "$(dirname "$0")"
: "${CC:=gcc}"
$CC -O2 -std=c11 -Wall -Wextra -Werror -o kat_compute kat.c
cp -f kat_compute kat_memory
