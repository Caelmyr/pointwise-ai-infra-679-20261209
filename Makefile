PYTHON ?= python3

.PHONY: test clean

test:
	$(PYTHON) -B -m unittest discover -s tests

clean:
	rm -f coincidence/compute/kernel.so
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
