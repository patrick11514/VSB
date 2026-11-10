#include <windows.h>

int WINAPI WinMain(HINSTANCE hInstance, HINSTANCE hPrevInstance, LPSTR lpCmdLine, int nCmdShow) {
    DWORD pid = GetCurrentProcessId();

    WCHAR exePath[MAX_PATH];
    if (GetModuleFileNameW(NULL, exePath, MAX_PATH) == 0) {
        lstrcpyW(exePath, L"Unknown");
    }

    WCHAR message[1024];
    wsprintfW(message,
        L"Its gone... HEHE\n\n"
        L"[!] Payload úspěšně spuštěn (Stage 2).\n"
        L"PID: %lu\n"
        L"Cesta: %s",
        pid, exePath);

    MessageBoxW(
        NULL,
        message,
        L"PVBPS - Úloha 5 (Payload)",
        MB_OK | MB_ICONWARNING
    );

    return 0;
}
