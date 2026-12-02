# Tests de la lógica pura del firmware, compilados para el PC.
#   make -C firmware/test/host
#
# test_proto usa el cJSON del registro de componentes: si falta, ejecutar antes
#   idf.py reconfigure   (en firmware/, descarga managed_components/)
CC ?= cc
CFLAGS ?= -std=c11 -Wall -Wextra -Werror -O1 -g -fsanitize=address,undefined
SRC_DIR := ../../main
CJSON_DIR := ../../managed_components/espressif__cjson/cJSON

TESTS := test_input_logic test_proto

.PHONY: run clean
.DEFAULT_GOAL := run

test_input_logic: test_input_logic.c $(SRC_DIR)/input_logic.c $(SRC_DIR)/input_logic.h
	$(CC) $(CFLAGS) -I$(SRC_DIR) -o $@ test_input_logic.c $(SRC_DIR)/input_logic.c

$(CJSON_DIR)/cJSON.c:
	@echo "Falta cJSON: ejecuta 'idf.py reconfigure' en firmware/ para descargar los componentes." && false

# cJSON es código de terceros: se compila sin -Werror.
cJSON.o: $(CJSON_DIR)/cJSON.c
	$(CC) -std=c11 -O1 -g -fsanitize=address,undefined -c -o $@ $<

test_proto: test_proto.c $(SRC_DIR)/proto.c $(SRC_DIR)/proto.h cJSON.o
	$(CC) $(CFLAGS) -I$(SRC_DIR) -I$(CJSON_DIR) -o $@ test_proto.c $(SRC_DIR)/proto.c cJSON.o

run: $(TESTS)
	@for t in $(TESTS); do ./$$t || exit 1; done

clean:
	rm -f $(TESTS) cJSON.o
