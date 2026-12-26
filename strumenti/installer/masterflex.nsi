; Masterflex-Setup-X.Y.Z.exe - installa e aggiorna il programma.
;
; Lo schema viene da LanUSB (packaging/windows/lanusb.nsi): NSIS 3,
; Unicode, MUI2; un'installazione gia' presente si riconosce e si aggiorna
; saltando le domande; /S /UPDATE aggiorna senza finestre (lo usa
; aggiornamenti.py); voce in "Programmi e funzionalita'" con il
; disinstallatore. Differenze volute:
;
; - si installa per l'utente (RequestExecutionLevel user, chiave in HKCU),
;   nella cartella di sempre (Desktop\software): l'aggiornamento senza
;   finestre parte dal programma acceso e non deve fermarsi su una richiesta
;   di Windows che nessuno vede. L'amministratore serve solo per la regola
;   del firewall, chiesto una volta alla prima installazione;
; - niente attivita' pianificata per rilanciarsi (in LanUSB serve perche' il
;   servizio che lancia l'installer viene fermato): qui chi lancia
;   (aggiornamenti.py) aspetta la fine;
; - il codice lo sostituisce manutenzione.py aggiorna, come da sempre:
;   ordini, scansioni, impostazioni, registri restano; il codice vecchio va
;   in backup\codice-<data>; MASTERFLEX.bat in uso arriva come .nuovo.
;
; Si costruisce con strumenti/installer/costruisci.sh (makensis anche su
; Linux), che passa VERSIONE, COMMIT, CARICO (cartella con software\ e
; pacchetti\) e USCITA.

Unicode true
ManifestSupportedOS Win7
SetCompressor /SOLID lzma
RequestExecutionLevel user

!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh

!ifndef VERSIONE
  !define VERSIONE "0.0.0"
!endif
!ifndef COMMIT
  !define COMMIT ""
!endif
!ifndef CARICO
  !error "manca -DCARICO=<cartella con software e pacchetti>"
!endif
!ifndef DIMENSIONE_KB
  !define DIMENSIONE_KB 60000
!endif
!ifndef USCITA
  !define USCITA "Masterflex-Setup-${VERSIONE}.exe"
!endif

!define NOME "Masterflex D1008"
!define CHIAVE "Software\Microsoft\Windows\CurrentVersion\Uninstall\MasterflexD1008"
!define PORTA "8080"

Name "${NOME}"
Caption "${NOME} ${VERSIONE}"
OutFile "${USCITA}"
InstallDir "$DESKTOP\software"
BrandingText "${NOME} ${VERSIONE}"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${VERSIONE}.0"
VIFileVersion "${VERSIONE}.0"

Var Aggiorna      ; 1 = nella cartella c'e' gia' il programma
Var Silenzioso    ; 1 = /UPDATE
Var PY            ; python.exe (3.8 a 32 bit), "" se non c'e'

!define MUI_ICON "..\finestra\masterflex.ico"
!define MUI_UNICON "..\finestra\masterflex.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${NOME} ${VERSIONE}"
!define MUI_WELCOMEPAGE_TEXT "Installa il programma dello scanner, oppure aggiorna quello che c'e' gia'.$\r$\n$\r$\nIn un aggiornamento ordini, scansioni, impostazioni e registri restano dove sono; il codice di prima va in backup.$\r$\n$\r$\nPython 3.8 e le librerie sono dentro l'installer: non serve internet."
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE SaltaCartella
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\Masterflex.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Apri Masterflex"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Italian"

VIAddVersionKey /LANG=${LANG_ITALIAN} "ProductName" "${NOME}"
VIAddVersionKey /LANG=${LANG_ITALIAN} "FileDescription" "${NOME} - installazione e aggiornamento"
VIAddVersionKey /LANG=${LANG_ITALIAN} "FileVersion" "${VERSIONE}"
VIAddVersionKey /LANG=${LANG_ITALIAN} "ProductVersion" "${VERSIONE}"
VIAddVersionKey /LANG=${LANG_ITALIAN} "LegalCopyright" "Software libero, vedi LICENSE"

; ----------------------------------------------------------------------------

Function .onInit
  StrCpy $Aggiorna 0
  StrCpy $Silenzioso 0
  StrCpy $PY ""
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  ${IfNot} ${Errors}
    StrCpy $Silenzioso 1
    SetSilent silent
  ${EndIf}
  ClearErrors
  ${GetOptions} $R0 "/PY=" $R1
  ${IfNot} ${Errors}
    StrCpy $PY $R1
  ${EndIf}
  ; un'installazione gia' registrata vince sulla cartella di serie (con /D
  ; la cartella la sceglie chi lancia)
  ReadRegStr $R2 HKCU "${CHIAVE}" "InstallLocation"
  ${If} "$INSTDIR" == "$DESKTOP\software"
  ${AndIf} "$R2" != ""
  ${AndIf} ${FileExists} "$R2\manutenzione.py"
    StrCpy $INSTDIR "$R2"
  ${EndIf}
FunctionEnd

; come in LanUSB: se il programma c'e' gia', niente domanda sulla cartella
Function SaltaCartella
  ${If} ${FileExists} "$INSTDIR\manutenzione.py"
    Abort
  ${EndIf}
FunctionEnd

; Python 3.8 a 32 bit negli stessi posti di :trova_python in MASTERFLEX.bat
Function TrovaPython
  ${If} $PY != ""
  ${AndIf} ${FileExists} "$PY"
    Return
  ${EndIf}
  StrCpy $PY ""
  ${If} ${FileExists} "$LOCALAPPDATA\Programs\Python\Python38-32\python.exe"
    StrCpy $PY "$LOCALAPPDATA\Programs\Python\Python38-32\python.exe"
  ${ElseIf} ${FileExists} "$PROGRAMFILES32\Python38-32\python.exe"
    StrCpy $PY "$PROGRAMFILES32\Python38-32\python.exe"
  ${ElseIf} ${FileExists} "C:\Python38-32\python.exe"
    StrCpy $PY "C:\Python38-32\python.exe"
  ${Else}
    nsExec::ExecToStack 'py -3.8-32 -c "import sys;print(sys.executable)"'
    Pop $0
    Pop $1
    ${If} $0 == 0
      ; l'uscita finisce con l'a capo: via
      ${Do}
        StrCpy $2 $1 1 -1
        ${If} $2 == "$\n"
        ${OrIf} $2 == "$\r"
          StrCpy $1 $1 -1
        ${Else}
          ${ExitDo}
        ${EndIf}
      ${Loop}
      ${If} ${FileExists} "$1"
        StrCpy $PY $1
      ${EndIf}
    ${EndIf}
  ${EndIf}
FunctionEnd

; la regola per il tablet: chiede l'amministratore una volta sola
Function Firewall
  nsExec::Exec 'netsh advfirewall firewall show rule name="filmscan ${PORTA}"'
  Pop $0
  ${If} $0 == 0
    DetailPrint "Firewall: regola per la porta ${PORTA} gia' presente."
    Return
  ${EndIf}
  DetailPrint "Firewall: apro la porta ${PORTA} per il tablet (Windows chiede conferma)..."
  ExecShell "runas" "$SYSDIR\netsh.exe" 'advfirewall firewall add rule name="filmscan ${PORTA}" dir=in action=allow protocol=TCP localport=${PORTA} profile=private' SW_HIDE
FunctionEnd

Section "Programma"
  SetDetailsPrint both
  InitPluginsDir
  DetailPrint "Estrazione della versione ${VERSIONE}..."
  SetDetailsPrint listonly
  SetOutPath "$PLUGINSDIR\nuovo"
  File /r "${CARICO}/*"
  SetDetailsPrint both

  CreateDirectory "$INSTDIR"
  ${If} ${FileExists} "$INSTDIR\manutenzione.py"
    StrCpy $Aggiorna 1
    Call TrovaPython
  ${EndIf}

  ${If} $Aggiorna == 1
  ${AndIf} $PY != ""
    ; come INSTALLA.bat: prima il manutenzione.py nuovo, poi lui sostituisce
    ; il codice (lista CODICE) e lascia i dati
    DetailPrint "Aggiornamento di $INSTDIR (Python: $PY)"
    CopyFiles /SILENT "$PLUGINSDIR\nuovo\software\manutenzione.py" "$INSTDIR"
    nsExec::ExecToLog '"$PY" "$INSTDIR\manutenzione.py" aggiorna "$PLUGINSDIR\nuovo"'
    Pop $0
    ${If} $0 != 0
      DetailPrint "manutenzione.py aggiorna non e' riuscito (uscita $0): nulla e' cambiato oltre a manutenzione.py."
      MessageBox MB_ICONSTOP "Aggiornamento non riuscito (uscita $0). I dettagli sono nella finestra." /SD IDOK
      SetErrorLevel 3
      Quit
    ${EndIf}
  ${Else}
    ; installazione nuova, o cartella senza Python: si copia tutto (i dati
    ; non sono nell'installer, quindi non si tocca niente dei clienti)
    DetailPrint "Copia del programma in $INSTDIR"
    CopyFiles /SILENT "$PLUGINSDIR\nuovo\software\*.*" "$INSTDIR"
  ${EndIf}

  ; Python e le wheel per installare senza internet
  ${If} ${FileExists} "$PLUGINSDIR\nuovo\pacchetti\*.*"
    CreateDirectory "$INSTDIR\pacchetti"
    CopyFiles /SILENT "$PLUGINSDIR\nuovo\pacchetti\*.*" "$INSTDIR\pacchetti"
  ${EndIf}

  ; MASTERFLEX.bat in uso non si sovrascrive: con /UPDATE lo scambia il
  ; riavvio (riavvia.py) o l'avvio dopo; a mano si scambia adesso
  ${If} $Silenzioso != 1
  ${AndIf} ${FileExists} "$INSTDIR\MASTERFLEX.bat.nuovo"
    Delete "$INSTDIR\MASTERFLEX.bat"
    Rename "$INSTDIR\MASTERFLEX.bat.nuovo" "$INSTDIR\MASTERFLEX.bat"
  ${EndIf}

  ${If} $Aggiorna == 1
  ${AndIf} $PY != ""
    ; librerie: se requirements.txt non e' cambiato non fa niente
    DetailPrint "Librerie..."
    nsExec::ExecToLog '"$PY" "$INSTDIR\manutenzione.py" librerie'
    Pop $0
    ${If} $0 != 0
      DetailPrint "Librerie non a posto (uscita $0): MASTERFLEX, voce Installa / ripara."
    ${EndIf}
  ${Else}
    ${If} $Silenzioso != 1
      Call Firewall
    ${EndIf}
    ; Python 3.8 a 32 bit dalla cartella pacchetti, librerie, cartelle,
    ; controlli di driver e SDK: e' la voce Installa di MASTERFLEX.bat
    DetailPrint "Python, librerie e controlli della macchina (qualche minuto)..."
    nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\MASTERFLEX.bat" installa silenzioso"'
    Pop $0
    ${If} $0 != 0
      DetailPrint "La voce Installa e' uscita con $0: si puo' ripetere da Masterflex, Installa / ripara."
    ${EndIf}
  ${EndIf}

  ; la versione installata: la leggono aggiornamenti.py e Masterflex.exe
  ${GetTime} "" "L" $0 $1 $2 $3 $4 $5 $6
  FileOpen $9 "$INSTDIR\versione.json" w
  FileWrite $9 '{"versione": "${VERSIONE}", "sha": "${COMMIT}", "installata": "$2-$1-$0 $4:$5:$6", "da": "installer"}'
  FileClose $9

  ; collegamenti
  CreateShortcut "$DESKTOP\${NOME}.lnk" "$INSTDIR\Masterflex.exe" "" "$INSTDIR\Masterflex.exe" 0
  CreateDirectory "$SMPROGRAMS\${NOME}"
  CreateShortcut "$SMPROGRAMS\${NOME}\${NOME}.lnk" "$INSTDIR\Masterflex.exe" "" "$INSTDIR\Masterflex.exe" 0
  CreateShortcut "$SMPROGRAMS\${NOME}\Menu classico (MASTERFLEX.bat).lnk" "$INSTDIR\MASTERFLEX.bat"
  CreateShortcut "$SMPROGRAMS\${NOME}\Disinstalla.lnk" "$INSTDIR\Disinstalla.exe"

  ; "Programmi e funzionalita'"
  WriteUninstaller "$INSTDIR\Disinstalla.exe"
  WriteRegStr HKCU "${CHIAVE}" "DisplayName" "${NOME}"
  WriteRegStr HKCU "${CHIAVE}" "DisplayVersion" "${VERSIONE}"
  WriteRegStr HKCU "${CHIAVE}" "Publisher" "${NOME}"
  WriteRegStr HKCU "${CHIAVE}" "DisplayIcon" "$INSTDIR\Masterflex.exe"
  WriteRegStr HKCU "${CHIAVE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${CHIAVE}" "UninstallString" '"$INSTDIR\Disinstalla.exe"'
  WriteRegStr HKCU "${CHIAVE}" "QuietUninstallString" '"$INSTDIR\Disinstalla.exe" /S'
  WriteRegStr HKCU "${CHIAVE}" "URLInfoAbout" "https://github.com/TheTartalex/gretag_masterflex"
  WriteRegDWORD HKCU "${CHIAVE}" "NoModify" 1
  WriteRegDWORD HKCU "${CHIAVE}" "NoRepair" 1
  WriteRegDWORD HKCU "${CHIAVE}" "EstimatedSize" ${DIMENSIONE_KB}

  DetailPrint "Fatto: ${NOME} ${VERSIONE} in $INSTDIR."
  SetErrorLevel 0
SectionEnd

; ----------------------------------------------------------------------------
; Il disinstallatore toglie solo quello che il programma ha messo fuori dalla
; sua cartella (avvio automatico, firewall, collegamenti, la voce nel
; Pannello di controllo). La cartella resta: dentro ci sono ordini,
; scansioni e impostazioni, e quelli si cancellano a mano, se si vuole.

Section "Uninstall"
  ${If} ${FileExists} "$INSTDIR\MASTERFLEX.bat"
    DetailPrint "Avvio automatico, regola del firewall, collegamento all'interfaccia..."
    nsExec::ExecToLog '"$SYSDIR\cmd.exe" /c ""$INSTDIR\MASTERFLEX.bat" disinstalla"'
    Pop $0
  ${EndIf}
  Delete "$DESKTOP\${NOME}.lnk"
  Delete "$SMPROGRAMS\${NOME}\${NOME}.lnk"
  Delete "$SMPROGRAMS\${NOME}\Menu classico (MASTERFLEX.bat).lnk"
  Delete "$SMPROGRAMS\${NOME}\Disinstalla.lnk"
  RMDir "$SMPROGRAMS\${NOME}"
  DeleteRegKey HKCU "${CHIAVE}"
  Delete "$INSTDIR\Disinstalla.exe"
  DetailPrint "La cartella $INSTDIR resta, con ordini, scansioni e impostazioni."
  MessageBox MB_ICONINFORMATION "Disinstallato.$\r$\n$\r$\nLa cartella $INSTDIR resta con ordini, scansioni e impostazioni: si cancella a mano, se non serve piu'." /SD IDOK
SectionEnd
