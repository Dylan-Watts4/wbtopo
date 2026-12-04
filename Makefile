CC      ?= gcc
CFLAGS  ?= -O2 -std=c11 -Wall -Wextra -Werror

wbtopo: wbtopo.c
	$(CC) $(CFLAGS) -o $@ $<

clean:
	rm -f wbtopo

.PHONY: clean
