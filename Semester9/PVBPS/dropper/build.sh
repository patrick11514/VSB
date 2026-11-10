#!/bin/bash
set -e

BUILD_TARGET="${1:-all}"

build_payload() {
    echo "[*] Building payload (inside.exe)..."
    x86_64-w64-mingw32-g++ -Wall -O2 -mwindows -s inside.cpp -o inside.exe
    echo "[+] Payload built: inside.exe ($(stat -c%s inside.exe 2>/dev/null || stat -f%z inside.exe) bytes)"
}

build_dropper() {
    if [ ! -s main.c ]; then
        echo "[-] Skipping main.c (file is currently empty)"
        return 0
    fi
    echo "[*] Building dropper (main.exe)..."
    x86_64-w64-mingw32-gcc -Wall -O2 -static main.c -lshell32 -o main.exe
    echo "[+] Dropper built: main.exe ($(stat -c%s main.exe 2>/dev/null || stat -f%z main.exe) bytes)"
}

case "$BUILD_TARGET" in
    payload)
        build_payload
        ;;
    dropper)
        build_dropper
        ;;
    all)
        build_payload
        build_dropper
        ;;
    *)
        echo "Usage: $0 [payload|dropper|all]"
        exit 1
        ;;
esac
