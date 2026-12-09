CC ?= cc
CFLAGS ?= -O3 -std=c11 -Wall -Wextra -Werror

coincidence/compute/kernel.so: coincidence/compute/kernel.c
	$(CC) $(CFLAGS) -shared -fPIC -o $@ $<

.PHONY: test clean

test: coincidence/compute/kernel.so
	python3 -B -m unittest discover -s tests

clean:
	rm -f coincidence/compute/kernel.so
