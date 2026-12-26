/*
 * Masterflex.exe - la finestra del programma, al posto della console.
 *
 * Win32 puro, senza dipendenze: gira su Windows 7 SP1 a 32 bit cosi' com'e'
 * (si compila con mingw-w64 i686, vedi costruisci.sh). Non contiene logica
 * di scansione: ogni tasto lancia una voce di MASTERFLEX.bat, che resta
 * l'unico punto in cui si decide cosa parte e come (e resta utilizzabile da
 * solo, anche per l'avvio automatico).
 *
 * - Avvia / Avvia senza motori: MASTERFLEX.bat senza console visibile; la
 *   finestra dell'agente parte ridotta a icona (FINESTRA_AGENTE=/min), i
 *   suoi messaggi restano a un clic.
 * - Le voci che fanno domande (collaudi, firmware, collegamento remoto...)
 *   aprono la loro console, come il menu di prima.
 * - Stato: interfaccia (la porta 8080 risponde), agente (la sua finestra),
 *   versione installata e aggiornamento (python aggiornamenti.py stato
 *   --breve, all'apertura e ogni 6 ore).
 * - Ferma: riavvia.py --ferma, che non ferma niente a lavoro in corso.
 *
 * Chiudere questa finestra non ferma la scansione.
 */
#ifndef UNICODE
#define UNICODE
#endif
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define _WIN32_WINNT 0x0601
#include <winsock2.h>
#include <windows.h>
#include <shellapi.h>
#include <commctrl.h>
#include <wchar.h>
#include <stdio.h>

#define PORTA 8080
#define ORE_CONTROLLO 6

enum {
    ID_AVVIA = 100, ID_SENZA, ID_APRI, ID_FERMA,
    ID_COLLAUDI, ID_FIRMWARE, ID_OSSERVATORE, ID_ORIGINALE,
    ID_AGGIORNA, ID_REMOTO, ID_AUTO, ID_INSTALLA,
    ID_REGISTRI, ID_MENU, ID_DISINSTALLA,
    ID_STATO = 300, ID_AGG_TESTO,
    TIMER_STATO = 1, TIMER_AGG = 2, TIMER_AVVIO = 3,
    WM_AGG = WM_APP + 1, WM_FERMATO
};

/* modo: 0 = senza console, 1 = console con pausa alla fine, 2 = console
   senza pausa (la voce si ferma da sola), 3 = console da amministratore */
typedef struct { int id; const wchar_t *testo; const wchar_t *azione; int modo; } Voce;

static const Voce VOCI[] = {
    {ID_AVVIA,       L"Avvia la scansione",              L"avvia si",              0},
    {ID_SENZA,       L"Avvia senza motori (prove)",      L"avvia-senza-motori si", 0},
    {ID_APRI,        L"Apri l'interfaccia",              NULL,                     0},
    {ID_FERMA,       L"Ferma interfaccia e agente",      NULL,                     0},
    {ID_COLLAUDI,    L"Collaudi dello scanner",          L"collaudo-scanner",      1},
    {ID_FIRMWARE,    L"Firmware del carrello",           L"firmware",              1},
    {ID_OSSERVATORE, L"Osservatore (programma originale)", L"osservatore",         1},
    {ID_ORIGINALE,   L"Stampa e densitometro originali", L"originale",             1},
    {ID_AGGIORNA,    L"Aggiorna",                        L"aggiorna",              2},
    {ID_REMOTO,      L"Collegamento remoto",             L"remoto",                1},
    {ID_AUTO,        L"Avvio automatico",                L"avvio-automatico",      1},
    {ID_INSTALLA,    L"Installa / ripara",               L"installa",              3},
    {ID_REGISTRI,    L"Cartella dei registri",           NULL,                     0},
    {ID_MENU,        L"Menu classico (console)",         L"",                      2},
};

static const wchar_t *SEZIONI[] = {L"Scansione", L"Macchina", L"Programma"};
static const int INIZIO_SEZIONE[] = {0, 4, 8, 14};

static HINSTANCE g_ist;
static HWND g_fin, g_stato, g_agg, g_tasto_agg;
static HFONT g_font, g_grassetto, g_titolo;
static wchar_t g_dir[MAX_PATH];          /* cartella del programma (accanto all'exe) */
static wchar_t g_bat[MAX_PATH];
static wchar_t g_py[MAX_PATH];           /* python.exe trovato, o "" */
static wchar_t g_versione[64];
static wchar_t g_testo_agg[512] = L"Aggiornamenti: controllo...";
static volatile LONG g_controllo_in_corso = 0;

/* ------------------------------------------------------------------------ */

static int esiste(const wchar_t *p) {
    DWORD a = GetFileAttributesW(p);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

/* Python 3.8 a 32 bit negli stessi posti di :trova_python in MASTERFLEX.bat */
static void trova_python(void) {
    static const wchar_t *posti[] = {
        L"%LOCALAPPDATA%\\Programs\\Python\\Python38-32\\python.exe",
        L"%ProgramFiles%\\Python38-32\\python.exe",
        L"%ProgramFiles(x86)%\\Python38-32\\python.exe",
        L"C:\\Python38-32\\python.exe",
    };
    wchar_t p[MAX_PATH];
    g_py[0] = 0;
    for (int i = 0; i < (int)(sizeof posti / sizeof *posti); i++) {
        if (ExpandEnvironmentStringsW(posti[i], p, MAX_PATH) && esiste(p)) {
            wcscpy(g_py, p);
            return;
        }
    }
}

/* "versione" (o lo sha del ramo) da versione.json: lettura a mano, il file
   lo scrivono l'installer e remoto.py, sempre su una riga */
static void leggi_versione(void) {
    wchar_t p[MAX_PATH];
    char buf[1024] = {0};
    swprintf(p, MAX_PATH, L"%ls\\versione.json", g_dir);
    wcscpy(g_versione, L"senza numero");
    FILE *f = _wfopen(p, L"rb");
    if (!f) return;
    size_t n = fread(buf, 1, sizeof buf - 1, f);
    fclose(f);
    buf[n] = 0;
    const char *chiavi[] = {"\"versione\"", "\"sha\""};
    for (int k = 0; k < 2; k++) {
        char *c = strstr(buf, chiavi[k]);
        if (!c) continue;
        c = strchr(c + strlen(chiavi[k]), '"');
        if (!c) continue;
        char *e = strchr(c + 1, '"');
        if (!e || e == c + 1) continue;
        int len = (int)(e - c - 1);
        if (k == 1 && len > 7) len = 7;
        wchar_t w[64];
        int m = MultiByteToWideChar(CP_UTF8, 0, c + 1, len, w, 63);
        w[m] = 0;
        swprintf(g_versione, 64, k == 0 ? L"%ls" : L"dal ramo main (%ls)", w);
        return;
    }
}

static int interfaccia_accesa(void) {
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) return 0;
    u_long nb = 1;
    ioctlsocket(s, FIONBIO, &nb);
    struct sockaddr_in a = {0};
    a.sin_family = AF_INET;
    a.sin_port = htons(PORTA);
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    connect(s, (struct sockaddr *)&a, sizeof a);
    fd_set w, e;
    FD_ZERO(&w); FD_ZERO(&e);
    FD_SET(s, &w); FD_SET(s, &e);
    struct timeval tv = {0, 300000};
    int ok = select(0, NULL, &w, &e, &tv) > 0 && FD_ISSET(s, &w) && !FD_ISSET(s, &e);
    closesocket(s);
    return ok;
}

static BOOL CALLBACK cerca_agente(HWND h, LPARAM lp) {
    wchar_t t[256];
    if (GetWindowTextW(h, t, 256) && wcsstr(t, L"Agente scanner")) {
        *(int *)lp = 1;
        return FALSE;
    }
    return TRUE;
}

static int agente_acceso(void) {
    int trovato = 0;
    EnumWindows(cerca_agente, (LPARAM)&trovato);
    return trovato;
}

static void aggiorna_stato(void) {
    wchar_t t[1024];
    int web = interfaccia_accesa(), ag = agente_acceso();
    swprintf(t, 1024,
             L"Interfaccia:  %ls\r\nAgente scanner:  %ls\r\nPython 3.8:  %ls\r\nVersione installata:  %ls",
             web ? L"accesa (porta 8080)" : L"spenta",
             ag ? L"acceso" : L"spento",
             g_py[0] ? L"trovato" : L"non trovato: usare Installa / ripara",
             g_versione);
    wchar_t prima[1024];
    GetWindowTextW(g_stato, prima, 1024);
    if (wcscmp(prima, t)) SetWindowTextW(g_stato, t);
    EnableWindow(GetDlgItem(g_fin, ID_FERMA), web || ag);
}

/* ------------------------------------------------------------------------ */

static void errore(const wchar_t *cosa) {
    wchar_t t[512];
    swprintf(t, 512, L"%ls\n\n(errore di Windows %lu)", cosa, GetLastError());
    MessageBoxW(g_fin, t, L"Masterflex D1008", MB_ICONERROR);
}

/* Una voce di MASTERFLEX.bat. Il .bat fa "cd" nella sua cartella da solo. */
static void lancia(const wchar_t *azione, int modo) {
    wchar_t riga[2048], cmd[MAX_PATH];
    if (!GetEnvironmentVariableW(L"ComSpec", cmd, MAX_PATH)) wcscpy(cmd, L"cmd.exe");
    if (!esiste(g_bat)) {
        MessageBoxW(g_fin, L"MASTERFLEX.bat non e' accanto a Masterflex.exe: reinstallare.",
                    L"Masterflex D1008", MB_ICONERROR);
        return;
    }
    if (modo == 3) {
        /* da amministratore (firewall, Python per tutti): Windows chiede conferma */
        swprintf(riga, 2048, L"/c \"\"%ls\" %ls & pause\"", g_bat, azione);
        SHELLEXECUTEINFOW se = {sizeof se};
        se.fMask = SEE_MASK_NOASYNC;
        se.hwnd = g_fin;
        se.lpVerb = L"runas";
        se.lpFile = cmd;
        se.lpParameters = riga;
        se.lpDirectory = g_dir;
        se.nShow = SW_SHOWNORMAL;
        if (!ShellExecuteExW(&se) && GetLastError() != ERROR_CANCELLED)
            errore(L"Non riesco ad aprire la voce da amministratore.");
        return;
    }
    swprintf(riga, 2048, modo == 1 ? L"\"%ls\" /c \"\"%ls\" %ls & pause\""
                                   : L"\"%ls\" /c \"\"%ls\" %ls\"", cmd, g_bat, azione);
    STARTUPINFOW si = {sizeof si};
    PROCESS_INFORMATION pi;
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = modo == 0 ? SW_HIDE : SW_SHOWNORMAL;
    if (!CreateProcessW(NULL, riga, NULL, NULL, FALSE, CREATE_NEW_CONSOLE, NULL, g_dir, &si, &pi)) {
        errore(L"Non riesco a lanciare MASTERFLEX.bat.");
        return;
    }
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
}

/* L'indirizzo col token del momento lo scrive l'interfaccia sul desktop a
   ogni avvio (Interfaccia scansione.url); senza, l'indirizzo nudo. */
static void apri_interfaccia(void) {
    wchar_t p[MAX_PATH], prof[MAX_PATH];
    if (GetEnvironmentVariableW(L"USERPROFILE", prof, MAX_PATH)) {
        swprintf(p, MAX_PATH, L"%ls\\Desktop\\Interfaccia scansione.url", prof);
        if (esiste(p) && (INT_PTR)ShellExecuteW(g_fin, L"open", p, NULL, NULL, SW_SHOWNORMAL) > 32)
            return;
    }
    ShellExecuteW(g_fin, L"open", L"http://127.0.0.1:8080/", NULL, NULL, SW_SHOWNORMAL);
}

static void apri_registri(void) {
    wchar_t p[MAX_PATH];
    swprintf(p, MAX_PATH, L"%ls\\log", g_dir);
    CreateDirectoryW(p, NULL);
    ShellExecuteW(g_fin, L"explore", p, NULL, NULL, SW_SHOWNORMAL);
}

/* Un comando Python senza finestra; l'uscita (testo) finisce in out. Ritorna
   il codice d'uscita, o -1. */
static int python_silenzioso(const wchar_t *argomenti, char *out, int dim, DWORD attesa_ms) {
    if (!g_py[0]) return -1;
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    HANDLE leggi, scrivi;
    if (!CreatePipe(&leggi, &scrivi, &sa, 0)) return -1;
    SetHandleInformation(leggi, HANDLE_FLAG_INHERIT, 0);
    wchar_t riga[1024];
    swprintf(riga, 1024, L"\"%ls\" %ls", g_py, argomenti);
    STARTUPINFOW si = {sizeof si};
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdOutput = si.hStdError = scrivi;
    si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    PROCESS_INFORMATION pi;
    BOOL ok = CreateProcessW(NULL, riga, NULL, NULL, TRUE, CREATE_NO_WINDOW, NULL, g_dir, &si, &pi);
    CloseHandle(scrivi);
    if (!ok) { CloseHandle(leggi); return -1; }
    int n = 0;
    DWORD letti, inizio = GetTickCount();
    for (;;) {
        DWORD disp = 0;
        if (PeekNamedPipe(leggi, NULL, 0, NULL, &disp, NULL) && disp) {
            char tmp[512];
            if (!ReadFile(leggi, tmp, sizeof tmp, &letti, NULL) || !letti) break;
            for (DWORD i = 0; i < letti && n < dim - 1; i++) out[n++] = tmp[i];
            continue;
        }
        if (WaitForSingleObject(pi.hProcess, 100) == WAIT_OBJECT_0) {
            char tmp[512];
            while (PeekNamedPipe(leggi, NULL, 0, NULL, &disp, NULL) && disp &&
                   ReadFile(leggi, tmp, sizeof tmp, &letti, NULL) && letti)
                for (DWORD i = 0; i < letti && n < dim - 1; i++) out[n++] = tmp[i];
            break;
        }
        if (GetTickCount() - inizio > attesa_ms) { TerminateProcess(pi.hProcess, 1); break; }
    }
    out[n] = 0;
    DWORD codice = (DWORD)-1;
    GetExitCodeProcess(pi.hProcess, &codice);
    CloseHandle(leggi);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return (int)codice;
}

/* "installata|ultima|stato" da aggiornamenti.py stato --breve */
static DWORD WINAPI controlla_aggiornamenti(LPVOID _) {
    char out[2048] = {0};
    wchar_t *t = (wchar_t *)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, 512 * sizeof(wchar_t));
    if (!g_py[0]) {
        wcscpy(t, L"Aggiornamenti: serve Python (Installa / ripara).");
    } else if (python_silenzioso(L"aggiornamenti.py stato --breve", out, sizeof out, 90000) < 0 && !out[0]) {
        wcscpy(t, L"Aggiornamenti: controllo non riuscito.");
    } else {
        char *riga = out, *nl = strpbrk(out, "\r\n");
        if (nl) *nl = 0;
        char *a = riga, *b = strchr(a, '|'), *c = b ? strchr(b + 1, '|') : NULL;
        if (!b || !c) {
            swprintf(t, 512, L"Aggiornamenti: risposta inattesa.");
        } else {
            *b++ = 0; *c++ = 0;
            wchar_t wb[64] = {0}, wc[400] = {0};
            MultiByteToWideChar(CP_ACP, 0, b, -1, wb, 63);
            MultiByteToWideChar(CP_ACP, 0, c, -1, wc, 399);
            if (!strcmp(c, "disponibile"))
                swprintf(t, 512, L"Disponibile la versione %ls: tasto Aggiorna.", wb);
            else if (!strcmp(c, "aggiornato"))
                swprintf(t, 512, L"Aggiornato: l'ultima versione pubblicata e' la %ls.", wb);
            else if (!strcmp(c, "fallita"))
                swprintf(t, 512, L"La versione %ls non si era installata: riprovare con Aggiorna.", wb);
            else
                swprintf(t, 512, L"Aggiornamenti: %ls.", wc);
        }
    }
    InterlockedExchange(&g_controllo_in_corso, 0);
    PostMessageW(g_fin, WM_AGG, 0, (LPARAM)t);
    return 0;
}

static void avvia_controllo(void) {
    if (InterlockedCompareExchange(&g_controllo_in_corso, 1, 0)) return;
    HANDLE h = CreateThread(NULL, 0, controlla_aggiornamenti, NULL, 0, NULL);
    if (h) CloseHandle(h); else InterlockedExchange(&g_controllo_in_corso, 0);
}

static DWORD WINAPI fai_fermata(LPVOID forza) {
    char out[4096] = {0};
    int c = python_silenzioso(forza ? L"riavvia.py --ferma --forza" : L"riavvia.py --ferma",
                              out, sizeof out, 120000);
    PostMessageW(g_fin, WM_FERMATO, (WPARAM)c, (LPARAM)forza);
    return 0;
}

static void ferma(int forza) {
    if (!g_py[0]) { MessageBoxW(g_fin, L"Serve Python: Installa / ripara.", L"Masterflex D1008", MB_ICONWARNING); return; }
    if (!forza && MessageBoxW(g_fin, L"Chiudo interfaccia e agente?\n\nSe c'e' un rullo in corso non si ferma niente.",
                              L"Masterflex D1008", MB_YESNO | MB_ICONQUESTION) != IDYES)
        return;
    EnableWindow(GetDlgItem(g_fin, ID_FERMA), FALSE);
    SetWindowTextW(g_agg, L"Chiusura di interfaccia e agente...");
    HANDLE h = CreateThread(NULL, 0, fai_fermata, (LPVOID)(INT_PTR)forza, 0, NULL);
    if (h) CloseHandle(h);
}

/* ------------------------------------------------------------------------ */

static void comando(int id) {
    if (id == ID_APRI) { apri_interfaccia(); return; }
    if (id == ID_REGISTRI) { apri_registri(); return; }
    if (id == ID_FERMA) { ferma(0); return; }
    int web = interfaccia_accesa();
    if ((id == ID_AVVIA || id == ID_SENZA) && web) {
        apri_interfaccia();                     /* e' gia' acceso: basta la pagina */
        return;
    }
    if (id == ID_AGGIORNA && web) {
        if (MessageBoxW(g_fin,
                L"Il programma e' acceso: l'aggiornamento si installa dall'interfaccia "
                L"(Macchina, Registri e aggiornamenti, Installa l'aggiornamento, poi Riavvia), "
                L"cosi' non si installa a meta' di un rullo.\n\nApro l'interfaccia?",
                L"Masterflex D1008", MB_YESNO | MB_ICONINFORMATION) == IDYES)
            apri_interfaccia();
        return;
    }
    if ((id == ID_COLLAUDI || id == ID_FIRMWARE || id == ID_OSSERVATORE || id == ID_INSTALLA) && web) {
        if (MessageBoxW(g_fin, L"Interfaccia e agente sono accesi e tengono lo scanner.\n"
                               L"Questa voce va usata a programma fermo (Ferma). Continuare lo stesso?",
                        L"Masterflex D1008", MB_YESNO | MB_ICONWARNING) != IDYES)
            return;
    }
    if (id == ID_DISINSTALLA) {
        wchar_t p[MAX_PATH];
        swprintf(p, MAX_PATH, L"%ls\\Disinstalla.exe", g_dir);
        if (esiste(p)) { ShellExecuteW(g_fin, L"open", p, NULL, g_dir, SW_SHOWNORMAL); return; }
        lancia(L"disinstalla", 1);
        return;
    }
    for (int i = 0; i < (int)(sizeof VOCI / sizeof *VOCI); i++)
        if (VOCI[i].id == id && VOCI[i].azione) {
            int modo = VOCI[i].modo;
            /* senza Python trovato l'avvio fallirebbe senza farsi vedere:
               allora con la console, cosi' il .bat dice cosa manca */
            if (modo == 0 && !g_py[0]) modo = 1;
            lancia(VOCI[i].azione, modo);
            if (id == ID_AVVIA || id == ID_SENZA) {
                SetWindowTextW(g_agg, L"Avvio: l'interfaccia si apre da sola fra qualche secondo; "
                                      L"lo scanner si collega in 1-3 minuti.");
                SetTimer(g_fin, TIMER_AVVIO, 90000, NULL);
            }
            return;
        }
}

#define LARGO 560
#define MARGINE 16
#define ALTO_TASTO 34

static HWND crea(const wchar_t *cls, const wchar_t *t, DWORD stile, int x, int y, int w, int h, int id, HFONT f) {
    HWND c = CreateWindowExW(0, cls, t, WS_CHILD | WS_VISIBLE | stile, x, y, w, h, g_fin,
                             (HMENU)(INT_PTR)id, g_ist, NULL);
    SendMessageW(c, WM_SETFONT, (WPARAM)f, TRUE);
    return c;
}

static void costruisci(void) {
    int y = MARGINE, w = LARGO - 2 * MARGINE, met = (w - 10) / 2;
    crea(L"STATIC", L"Masterflex D1008", 0, MARGINE, y, w, 30, -1, g_titolo);
    y += 36;
    g_stato = crea(L"STATIC", L"", SS_LEFT, MARGINE, y, w, 72, ID_STATO, g_font);
    y += 76;
    g_agg = crea(L"STATIC", g_testo_agg, SS_LEFT, MARGINE, y, w, 34, ID_AGG_TESTO, g_font);
    y += 40;
    for (int s = 0; s < 3; s++) {
        crea(L"STATIC", SEZIONI[s], 0, MARGINE, y, w, 20, -1, g_grassetto);
        y += 24;
        int n = 0;
        for (int i = INIZIO_SEZIONE[s]; i < INIZIO_SEZIONE[s + 1]; i++, n++) {
            int x = MARGINE + (n % 2) * (met + 10);
            DWORD st = BS_PUSHBUTTON | WS_TABSTOP | (VOCI[i].id == ID_AVVIA ? BS_DEFPUSHBUTTON : 0);
            HWND b = crea(L"BUTTON", VOCI[i].testo, st, x, y, met, ALTO_TASTO, VOCI[i].id,
                          VOCI[i].id == ID_AVVIA ? g_grassetto : g_font);
            if (VOCI[i].id == ID_AGGIORNA) g_tasto_agg = b;
            if (n % 2) y += ALTO_TASTO + 8;
        }
        if (n % 2) y += ALTO_TASTO + 8;
        y += 6;
    }
    crea(L"BUTTON", L"Disinstalla...", BS_PUSHBUTTON | WS_TABSTOP, LARGO - MARGINE - 120, y, 120, 26,
         ID_DISINSTALLA, g_font);
    crea(L"STATIC", L"Chiudere questa finestra non ferma la scansione.", 0, MARGINE, y + 5,
         w - 130, 20, -1, g_font);
    y += 26 + MARGINE;
    RECT r = {0, 0, LARGO, y};
    AdjustWindowRect(&r, WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX, FALSE);
    SetWindowPos(g_fin, NULL, 0, 0, r.right - r.left, r.bottom - r.top, SWP_NOMOVE | SWP_NOZORDER);
}

static LRESULT CALLBACK finestra(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    switch (m) {
    case WM_CREATE:
        g_fin = h;
        costruisci();
        aggiorna_stato();
        SetTimer(h, TIMER_STATO, 2000, NULL);
        SetTimer(h, TIMER_AGG, ORE_CONTROLLO * 3600 * 1000, NULL);
        avvia_controllo();
        return 0;
    case WM_TIMER:
        if (wp == TIMER_STATO) aggiorna_stato();
        else if (wp == TIMER_AGG) avvia_controllo();
        else if (wp == TIMER_AVVIO) {
            KillTimer(h, TIMER_AVVIO);
            if (!interfaccia_accesa())
                MessageBoxW(h, L"Dopo 90 secondi l'interfaccia non e' accesa.\n\n"
                               L"Il motivo e' scritto in log\\programma (Cartella dei registri); "
                               L"per vederlo a schermo, Menu classico e voce 1.",
                            L"Masterflex D1008", MB_ICONWARNING);
            else
                SetWindowTextW(g_agg, g_testo_agg);
        }
        return 0;
    case WM_AGG: {
        wchar_t *t = (wchar_t *)lp;
        wcsncpy(g_testo_agg, t, 511);
        SetWindowTextW(g_agg, t);
        if (wcsstr(t, L"Disponibile la versione"))
            SetWindowTextW(g_tasto_agg, L"Aggiorna adesso");
        HeapFree(GetProcessHeap(), 0, t);
        leggi_versione();
        return 0;
    }
    case WM_FERMATO:
        if ((int)wp == 2 && !lp) {
            SetWindowTextW(g_agg, g_testo_agg);
            if (MessageBoxW(h, L"C'e' un lavoro in corso (rullo, calibrazione o elaborazione).\n\n"
                               L"Meglio aspettare, o premere Fine rullo nell'interfaccia. Fermare lo stesso?",
                            L"Masterflex D1008", MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2) == IDYES)
                ferma(1);
        } else {
            SetWindowTextW(g_agg, (int)wp == 0 ? L"Interfaccia e agente chiusi."
                                               : L"Chiusura non riuscita: vedi log\\programma.");
        }
        aggiorna_stato();
        return 0;
    case WM_COMMAND:
        if (HIWORD(wp) == BN_CLICKED) comando(LOWORD(wp));
        return 0;
    case WM_CTLCOLORSTATIC:
        SetBkMode((HDC)wp, TRANSPARENT);
        return (LRESULT)GetSysColorBrush(COLOR_BTNFACE);
    case WM_DESTROY:
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(h, m, wp, lp);
}

int WINAPI wWinMain(HINSTANCE ist, HINSTANCE prec, PWSTR riga, int mostra) {
    (void)prec; (void)riga;
    /* una finestra sola: la seconda volta si porta in primo piano la prima */
    CreateMutexW(NULL, TRUE, L"MasterflexD1008-Finestra");
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        HWND c = FindWindowW(L"MasterflexD1008", NULL);
        if (c) { ShowWindow(c, SW_RESTORE); SetForegroundWindow(c); }
        return 0;
    }
    g_ist = ist;
    INITCOMMONCONTROLSEX icc = {sizeof icc, ICC_STANDARD_CLASSES};
    InitCommonControlsEx(&icc);
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);

    GetModuleFileNameW(NULL, g_dir, MAX_PATH);
    wchar_t *barra = wcsrchr(g_dir, L'\\');
    if (barra) *barra = 0;
    swprintf(g_bat, MAX_PATH, L"%ls\\MASTERFLEX.bat", g_dir);
    trova_python();
    leggi_versione();
    /* ereditata da MASTERFLEX.bat e dai suoi figli: la finestra dell'agente
       parte ridotta a icona, e cosi' il riavvio (riavvia.py) */
    SetEnvironmentVariableW(L"FINESTRA_AGENTE", L"/min");

    NONCLIENTMETRICSW ncm = {sizeof ncm};
    SystemParametersInfoW(SPI_GETNONCLIENTMETRICS, sizeof ncm, &ncm, 0);
    LOGFONTW lf = ncm.lfMessageFont;
    lf.lfHeight = -15;
    g_font = CreateFontIndirectW(&lf);
    lf.lfWeight = FW_BOLD;
    g_grassetto = CreateFontIndirectW(&lf);
    lf.lfHeight = -22;
    g_titolo = CreateFontIndirectW(&lf);

    WNDCLASSEXW wc = {sizeof wc};
    wc.lpfnWndProc = finestra;
    wc.hInstance = ist;
    wc.hIcon = LoadIconW(ist, MAKEINTRESOURCEW(1));
    wc.hIconSm = (HICON)LoadImageW(ist, MAKEINTRESOURCEW(1), IMAGE_ICON, 16, 16, 0);
    wc.hCursor = LoadCursorW(NULL, (LPCWSTR)IDC_ARROW);
    wc.hbrBackground = (HBRUSH)(COLOR_BTNFACE + 1);
    wc.lpszClassName = L"MasterflexD1008";
    RegisterClassExW(&wc);
    HWND h = CreateWindowExW(0, wc.lpszClassName, L"Masterflex D1008",
                             WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX,
                             CW_USEDEFAULT, CW_USEDEFAULT, LARGO, 600, NULL, NULL, ist, NULL);
    ShowWindow(h, mostra);
    UpdateWindow(h);
    MSG msg;
    while (GetMessageW(&msg, NULL, 0, 0) > 0) {
        if (IsDialogMessageW(h, &msg)) continue;
        TranslateMessage(&msg);
        DispatchMessageW(&msg);
    }
    WSACleanup();
    return 0;
}
