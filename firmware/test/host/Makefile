# Tests de la lógica pura del firmware, compilados para el PC.
#   make -C firmware/test/host
CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC_DIR := ../../main

test_input_logic: test_input_logic.c $(SRC_DIR)/input_logic.c $(SRC_DIR)/input_logic.h
	$(CC) $(CFLAGS) -I$(SRC_DIR) -o $@ test_input_logic.c $(SRC_DIR)/input_logic.c

.PHONY: run clean
.DEFAULT_GOAL := run
run: test_input_logic
	./test_input_logic

clean:
	rm -f test_input_logic
