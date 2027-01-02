; KHÔI PHỤC TỪ BỘ CÀI 2.5.0, KHÔNG PHẢI MÃ NGUỒN GỐC.
; 7-Zip đọc ngược từ file .exe, nên tên hàm bị đổi và vài lệnh bị đọc sai (có dấu !!!!). Chỉ để tra cứu, không biên dịch thẳng được. Xem DOC-TRUOC.md.

; NSIS script (UTF-8) NSIS-3 Unicode BadCmd=11
; Uninstall

Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64

; --------------------
; HEADER SIZE: 10372
; START HEADER SIZE: 300
; MAX STRING LENGTH: 1024
; STRING CHARS: 2217

OutFile [NSIS].exe
!include WinMessages.nsh

ShowUninstDetails nevershow


; --------------------
; LANG TABLES: 1
; LANG STRINGS: 60

Name "Sổ giao dịch"
BrandingText " "

; LANG: 1066
LangString LSTR_0 1066 " "
LangString LSTR_1 1066 "Gỡ bỏ $(LSTR_2)"
LangString LSTR_2 1066 "Sổ giao dịch"
LangString LSTR_5 1066 "Không thể ghi: "
LangString LSTR_8 1066 "Không thể tìm thấy biểu tượng: "
LangString LSTR_9 1066 "Không thể nạp: "
LangString LSTR_11 1066 "Tạo lối tắt: "
LangString LSTR_12 1066 "Tạo trình gỡ bỏ: "
LangString LSTR_13 1066 "Xóa tập tin: "
LangString LSTR_14 1066 "Xóa khi khởi động lại: "
LangString LSTR_15 1066 "Lỗi khi tạo lối tắt: "
LangString LSTR_16 1066 "Lỗi khi tạo: "
LangString LSTR_17 1066 "Lỗi khi giải nén dữ liệu! Có thể trình cài đặt đã bị hỏng?"
LangString LSTR_20 1066 "Thực thi: "
LangString LSTR_21 1066 "Trích xuất: "
LangString LSTR_22 1066 "Trích xuất: lôi khi ghi vào tập tin "
LangString LSTR_23 1066 "Trình cài đặt bị hỏng: mã tác vụ bất hợp lệ"
LangString LSTR_24 1066 "Không có OLE cho: "
LangString LSTR_25 1066 "Thư mục đầu ra: "
LangString LSTR_26 1066 "Xóa thư mục: "
LangString LSTR_29 1066 "Đã bỏ qua: "
LangString LSTR_30 1066 "Sao chép Chi tiết vào Clipboard"
LangString LSTR_36 1066 "Gỡ bỏ $(LSTR_59)"
LangString LSTR_37 1066 "Gỡ bỏ $(LSTR_59) khỏi máy tính của bạn."
LangString LSTR_38 1066 "Gỡ bỏ"
LangString LSTR_39 1066 "Vui lòng đợi trong khi $(LSTR_59) đang được gỡ bỏ."
LangString LSTR_40 1066 "Gỡ bỏ hoàn tất"
LangString LSTR_41 1066 "Việc gỡ bỏ đã hoàn tất thành công."
LangString LSTR_42 1066 "Gỡ bỏ bị hủy"
LangString LSTR_43 1066 "Việc gỡ bỏ không hoàn tất thành công."
LangString LSTR_44 1066 "MS Shell Dlg"
LangString LSTR_45 1066 8
LangString LSTR_46 1066 "Lỗi khi mở tập tin để ghi: $\r$\n$\r$\n$0$\r$\n$\r$\nNhấn “Hủy bỏ” để ngừng việc cài đặt,$\r$\n“Thử lại” để thử lần nữa, hoặc$\r$\n“Bỏ qua” để bỏ qua tập tin này."
LangString LSTR_47 1066 "Tùy biến"
LangString LSTR_48 1066 "Hủy bỏ"
LangString LSTR_49 1066 "Đang gỡ bỏ khỏi:"
LangString LSTR_50 1066 "< &Lùi"
LangString LSTR_51 1066 "&Gỡ bỏ"
LangString LSTR_52 1066 "Nhấn “Gỡ bỏ” để bắt đầu việc gỡ bỏ."
LangString LSTR_53 1066 "&Hiện chi tiết"
LangString LSTR_54 1066 "Hoàn thành"
LangString LSTR_55 1066 "&Tiến >"
LangString LSTR_56 1066 "Nhấn Tiến để tiếp tục."
LangString LSTR_57 1066 " "
LangString LSTR_58 1066 Đón&g
LangString LSTR_59 1066 "Sổ giao dịch"


; --------------------
; VARIABLES: 29

Var _0_
Var _1_
Var _2_
Var _3_
Var _4_
Var _5_
Var _6_
Var _7_
Var _8_
Var _9_
Var _10_
Var _11_
Var _12_
Var _13_
Var _14_
Var _15_
Var _16_
Var _17_
Var _18_
Var _19_
Var _20_
Var _21_
Var _22_
Var _23_
Var _24_
Var _25_
Var _26_
Var _27_
Var _28_


InstType un.$(LSTR_47)    ;  "Tùy biến"
; uninstchild = $TEMP\Un.exe
; uninstcmd = "$\"$TEMP\Un.exe$\" $0 _?=$INSTDIR\"
; wininit = $WINDIR\wininit.ini


; --------------------
; PAGES: 3

; Page 0
UninstPage uninstConfirm func_0 func_3 func_8 /ENABLECANCEL
  DirVar $CMDLINE
  UninstallText "Phần mềm sẽ được gỡ khỏi máy. Sổ lệnh ở thư mục SoGiaoDich trong thư mục người dùng vẫn được giữ lại." $(LSTR_49)    ;  "Đang gỡ bỏ khỏi:"

; Page 1
UninstPage instfiles func_9 func_12 func_18
  CompletedText $(LSTR_54)    ;  "Hoàn thành"
  DetailsButtonText $(LSTR_53)    ;  "&Hiện chi tiết"

/*
; Page 2
UninstPage COMPLETED
*/


; --------------------
; SECTIONS: 1
; COMMANDS: 109

Function func_0    ; Page 0, Pre
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_36)    ;  "Gỡ bỏ $(LSTR_59)" "Sổ giao dịch"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_37)    ;  "Gỡ bỏ $(LSTR_59) khỏi máy tính của bạn." "Sổ giao dịch"
FunctionEnd


Function func_3    ; Page 0, Show
  FindWindow $_28_ "#32770" "" $HWNDPARENT
  GetDlgItem $_29_ $_28_ 1006
  GetDlgItem $_30_ $_28_ 1029
  GetDlgItem $_31_ $_28_ 1000
FunctionEnd


Function func_8    ; Page 0, Leave
FunctionEnd


Function func_9    ; Page 1, Pre
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_38)    ;  "Gỡ bỏ"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_39)    ;  "Vui lòng đợi trong khi $(LSTR_59) đang được gỡ bỏ." "Sổ giao dịch"
FunctionEnd


Function func_12    ; Page 1, Show
  FindWindow $_12_ "#32770" "" $HWNDPARENT
  GetDlgItem $_13_ $_12_ 1006
  GetDlgItem $_14_ $_12_ 1004
  GetDlgItem $_15_ $_12_ 1027
  GetDlgItem $_16_ $_12_ 1016
FunctionEnd


Function func_18    ; Page 1, Leave
  IfAbort label_22
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_40)    ;  "Gỡ bỏ hoàn tất"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_41)    ;  "Việc gỡ bỏ đã hoàn tất thành công."
  Goto label_24
label_22:
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_42)    ;  "Gỡ bỏ bị hủy"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_43)    ;  "Việc gỡ bỏ không hoàn tất thành công."
label_24:
FunctionEnd


Function .onGUIInit
  GetDlgItem $_0_ $HWNDPARENT 1037
  CreateFont $_1_ $(LSTR_44) $(LSTR_45) 700    ;  "MS Shell Dlg" 8
  SendMessage $_0_ ${WM_SETFONT} $_1_ 0
  GetDlgItem $_2_ $HWNDPARENT 1038
  SetCtlColors $_0_ 0x000000 0xFFFFFF
  SetCtlColors $_2_ 0x000000 0xFFFFFF
  GetDlgItem $_3_ $HWNDPARENT 1034
  SetCtlColors $_3_ "" 0xFFFFFF
  GetDlgItem $_4_ $HWNDPARENT 1039
  SetCtlColors $_4_ "" 0xFFFFFF
  GetDlgItem $_6_ $HWNDPARENT 1028
  SetCtlColors $_6_ /BRANDING ""
  GetDlgItem $_5_ $HWNDPARENT 1256
  SetCtlColors $_5_ /BRANDING ""
  SendMessage $_5_ ${WM_SETTEXT} 0 "STR:$(LSTR_0) "    ;  " "
  GetDlgItem $_7_ $HWNDPARENT 1035
  GetDlgItem $_8_ $HWNDPARENT 1045
  GetDlgItem $_9_ $HWNDPARENT 1
  GetDlgItem $_10_ $HWNDPARENT 2
  GetDlgItem $_11_ $HWNDPARENT 3
FunctionEnd


Function .onUserAbort
FunctionEnd


Function func_47
  IfFileExists $INSTDIR\SoGiaoDich.exe 0 label_62
  ClearErrors
  FileOpen $0 $INSTDIR\SoGiaoDich.exe a
  IfErrors 0 label_61
  MessageBox MB_OKCANCEL|MB_ICONINFORMATION "Sổ giao dịch đang mở. Bấm OK để đóng phần mềm rồi tiếp tục." /SD IDOK IDOK label_53
  Abort
label_53:
  nsExec::Exec "$\"$SYSDIR\taskkill.exe$\" /F /T /IM SoGiaoDich.exe"
    ; Call Initialize_____Plugins
    ; SetOverwrite off
    ; File $PLUGINSDIR\nsExec.dll
    ; SetDetailsPrint lastused
    ; Push "$\"$SYSDIR\taskkill.exe$\" /F /T /IM SoGiaoDich.exe"
    ; CallInstDLL $PLUGINSDIR\nsExec.dll Exec
  Pop $0
  Sleep 1200
  Goto label_62
label_61:
  FileClose $0
label_62:
FunctionEnd


Function .onInit
  Call func_47
FunctionEnd


Section Uninstall ; Section_0
  SetShellVarContext current
  IfFileExists $INSTDIR\SoGiaoDich.exe label_68
  Abort
label_68:
  Delete $INSTDIR\LICENSE
  Delete $INSTDIR\LICENSES.chromium.html
  Delete $INSTDIR\SoGiaoDich.exe
  Delete $INSTDIR\chrome_100_percent.pak
  Delete $INSTDIR\chrome_200_percent.pak
  Delete $INSTDIR\d3dcompiler_47.dll
  Delete $INSTDIR\dxcompiler.dll
  Delete $INSTDIR\electron_wer.dll
  Delete $INSTDIR\ffmpeg.dll
  Delete $INSTDIR\icudtl.dat
  RMDir /r $INSTDIR\locales
  RMDir /r $INSTDIR\resources
  Delete $INSTDIR\resources.pak
  Delete $INSTDIR\snapshot_blob.bin
  Delete $INSTDIR\v8_context_snapshot.bin
  Delete $INSTDIR\version
  Delete $INSTDIR\vk_swiftshader.dll
  Delete $INSTDIR\vk_swiftshader_icd.json
  Delete $INSTDIR\vulkan-1.dll
  Delete "$INSTDIR\Go cai dat.exe"
  RMDir $INSTDIR
  RMDir /r $APPDATA\SoGiaoDich
  Delete "$SMPROGRAMS\Sổ giao dịch.lnk"
  Delete "$DESKTOP\Sổ giao dịch.lnk"
  DeleteRegValue HKCU Software\Microsoft\Windows\CurrentVersion\Run SoGiaoDich
  DeleteRegKey HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich
SectionEnd


/*
Function Initialize_____Plugins
  SetDetailsPrint lastused
  StrCmp $PLUGINSDIR "" 0 label_105
  Push $0
  SetErrors
  GetTempFileName $0
  Delete $0
  CreateDirectory $0 ; !!!! Unknown Params:  $0 "" ProgramFilesDir   ; 993 0 1
  IfErrors label_106
  StrCpy $PLUGINSDIR $0
  Pop $0
label_105:
  Return

label_106:
  MessageBox MB_OK|MB_ICONSTOP "Error! Can't initialize plug-ins directory. Please try again later." /SD IDOK
  Quit
FunctionEnd
*/



; --------------------
; UNREFERENCED STRINGS:

/*
17 CommonFilesDir
32 "C:\Program Files"
49 $PROGRAMFILES
52 "$PROGRAMFILES\Common Files"
68 $COMMONFILES
*/
