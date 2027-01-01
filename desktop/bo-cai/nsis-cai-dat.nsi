; KHÔI PHỤC TỪ BỘ CÀI 2.5.0, KHÔNG PHẢI MÃ NGUỒN GỐC.
; 7-Zip đọc ngược từ file .exe, nên tên hàm bị đổi và vài lệnh bị đọc sai (có dấu !!!!). Chỉ để tra cứu, không biên dịch thẳng được. Xem DOC-TRUOC.md.

; NSIS script (UTF-8) NSIS-3 Unicode BadCmd=11
; Install

Unicode true
SetCompressor /SOLID lzma
SetCompressorDictSize 64

; --------------------
; HEADER SIZE: 84232
; START HEADER SIZE: 300
; MAX STRING LENGTH: 1024
; STRING CHARS: 18511

OutFile [NSIS].exe
!include WinMessages.nsh

ShowInstDetails nevershow


; --------------------
; LANG TABLES: 1
; LANG STRINGS: 60

Name "Sổ giao dịch"
BrandingText " "

; LANG: 1066
LangString LSTR_0 1066 " "
LangString LSTR_1 1066 "Cài Sổ giao dịch 2.5.0"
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
LangString LSTR_36 1066 "Cài đặt"
LangString LSTR_37 1066 "Vui lòng đợi trong khi $(LSTR_59) đang được cài đặt."
LangString LSTR_38 1066 "Cài đặt hoàn tất"
LangString LSTR_39 1066 "Việc cài đặt đã hoàn tất thành công."
LangString LSTR_40 1066 "Cài đặt bị hủy"
LangString LSTR_41 1066 "Việc cài đặt không hoàn tất thành công."
LangString LSTR_42 1066 "Lỗi khi mở tập tin để ghi: $\r$\n$\r$\n$0$\r$\n$\r$\nNhấn “Hủy bỏ” để ngừng việc cài đặt,$\r$\n“Thử lại” để thử lần nữa, hoặc$\r$\n“Bỏ qua” để bỏ qua tập tin này."
LangString LSTR_43 1066 "&Hoàn thành"
LangString LSTR_44 1066 0
LangString LSTR_45 1066 "MS Shell Dlg"
LangString LSTR_46 1066 "Máy tính của bạn phải được khởi động lại để hoàn tất việc cài đặt $(LSTR_59). Bạn có muốn khởi động lại ngay không?"
LangString LSTR_47 1066 "Khởi động lại ngay"
LangString LSTR_48 1066 "Tôi muốn khởi động lại sau"
LangString LSTR_49 1066 8
LangString LSTR_50 1066 "Tùy biến"
LangString LSTR_51 1066 "Hủy bỏ"
LangString LSTR_52 1066 "&Hiện chi tiết"
LangString LSTR_53 1066 "Hoàn thành"
LangString LSTR_54 1066 "< &Lùi"
LangString LSTR_55 1066 "&Tiến >"
LangString LSTR_56 1066 "Nhấn Tiến để tiếp tục."
LangString LSTR_57 1066 " "
LangString LSTR_58 1066 Đón&g
LangString LSTR_59 1066 "Sổ giao dịch"


; --------------------
; VARIABLES: 34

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
Var _29_
Var _30_
Var _31_
Var _32_
Var _33_


InstType $(LSTR_50)    ;  "Tùy biến"
InstallDir $LOCALAPPDATA\Programs\SoGiaoDich
; install_directory_auto_append = SoGiaoDich
; wininit = $WINDIR\wininit.ini


; --------------------
; PAGES: 3

; Page 0
Page instfiles func_0 func_3 func_9
  CompletedText $(LSTR_53)    ;  "Hoàn thành"
  DetailsButtonText $(LSTR_52)    ;  "&Hiện chi tiết"

/*
; Page 1
Page COMPLETED
*/

; Page 2
Page custom func_42 func_239


; --------------------
; SECTIONS: 1
; COMMANDS: 1583

Function func_0    ; Page 0, Pre
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_36)    ;  "Cài đặt"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_37)    ;  "Vui lòng đợi trong khi $(LSTR_59) đang được cài đặt." "Sổ giao dịch"
FunctionEnd


Function func_3    ; Page 0, Show
  FindWindow $_12_ "#32770" "" $HWNDPARENT
  GetDlgItem $_13_ $_12_ 1006
  GetDlgItem $_14_ $_12_ 1004
  GetDlgItem $_15_ $_12_ 1027
  GetDlgItem $_16_ $_12_ 1016
FunctionEnd


Function func_9    ; Page 0, Leave
  IfAbort label_13
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_38)    ;  "Cài đặt hoàn tất"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_39)    ;  "Việc cài đặt đã hoàn tất thành công."
  Goto label_15
label_13:
  SendMessage $_0_ ${WM_SETTEXT} 0 STR:$(LSTR_40)    ;  "Cài đặt bị hủy"
  SendMessage $_2_ ${WM_SETTEXT} 0 STR:$(LSTR_41)    ;  "Việc cài đặt không hoàn tất thành công."
label_15:
  IfAbort label_16
label_16:
FunctionEnd


Function func_17
  InitPluginsDir
    ; Call Initialize_____Plugins
    ; SetDetailsPrint lastused
  File $PLUGINSDIR\modern-wizard.bmp
  SetAutoClose true
FunctionEnd


Function func_22
  LockWindow on
  ShowWindow $_6_ ${SW_HIDE}
  ShowWindow $_5_ ${SW_HIDE}
  ShowWindow $_0_ ${SW_HIDE}
  ShowWindow $_2_ ${SW_HIDE}
  ShowWindow $_4_ ${SW_HIDE}
  ShowWindow $_7_ ${SW_HIDE}
  ShowWindow $_8_ ${SW_SHOWNORMAL}
  LockWindow off
FunctionEnd


Function func_32
  LockWindow on
  ShowWindow $_6_ ${SW_SHOWNORMAL}
  ShowWindow $_5_ ${SW_SHOWNORMAL}
  ShowWindow $_0_ ${SW_SHOWNORMAL}
  ShowWindow $_2_ ${SW_SHOWNORMAL}
  ShowWindow $_4_ ${SW_SHOWNORMAL}
  ShowWindow $_7_ ${SW_SHOWNORMAL}
  ShowWindow $_8_ ${SW_HIDE}
  LockWindow off
FunctionEnd


Function func_42    ; Page 2, Pre
  SendMessage $_9_ ${WM_SETTEXT} 0 STR:$(LSTR_43)    ;  "&Hoàn thành"
  nsDialogs::Create 1044
    ; Call Initialize_____Plugins
    ; SetOverwrite off
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push 1044
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll Create
  Pop $_17_
  nsDialogs::SetRTL $(LSTR_44)    ;  0
    ; Call Initialize_____Plugins
    ; AllowSkipFiles off
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push $(LSTR_44)    ;  0
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll SetRTL
  SetCtlColors $_17_ "" 0xFFFFFF
  nsDialogs::CreateControl STATIC 0x40000000|0x10000000|0x04000000|0x0000000E|0x00000100 0 0u 0u 109u 193u ""
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push ""
    ; Push 193u
    ; Push 109u
    ; Push 0u
    ; Push 0u
    ; Push 0
    ; Push 0x40000000|0x10000000|0x04000000|0x0000000E|0x00000100
    ; Push STATIC
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_18_
  SetBrandingImage /IMGID=144 "" ; !!!! Unknown Params:  "" $PLUGINSDIR\modern-wizard.bmp $_18_ $(LSTR_1073676015)   ; 51 144 313 3221291280    ;     ; !!! ERROR: langStr
  IfRebootFlag 0 label_135
  nsDialogs::CreateControl STATIC 0x40000000|0x10000000|0x04000000|0x00000100 0x00000020 120u 10u 195u 28u "Đã cài xong"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push "Đã cài xong"
    ; Push 28u
    ; Push 195u
    ; Push 10u
    ; Push 120u
    ; Push 0x00000020
    ; Push 0x40000000|0x10000000|0x04000000|0x00000100
    ; Push STATIC
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_20_
  SetCtlColors $_20_ 0x000000 0xFFFFFF
  CreateFont $_21_ $(LSTR_45) 12 700    ;  "MS Shell Dlg"
  SendMessage $_20_ ${WM_SETFONT} $_21_ 0
  nsDialogs::CreateControl STATIC 0x40000000|0x10000000|0x04000000|0x00000100 0x00000020 120u 45u 195u 40u $(LSTR_46)    ;  "Máy tính của bạn phải được khởi động lại để hoàn tất việc cài đặt $(LSTR_59). Bạn có muốn khởi động lại ngay không?" "Sổ giao dịch"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push $(LSTR_46)    ;  "Máy tính của bạn phải được khởi động lại để hoàn tất việc cài đặt $(LSTR_59). Bạn có muốn khởi động lại ngay không?" "Sổ giao dịch"
    ; Push 40u
    ; Push 195u
    ; Push 45u
    ; Push 120u
    ; Push 0x00000020
    ; Push 0x40000000|0x10000000|0x04000000|0x00000100
    ; Push STATIC
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_22_
  SetCtlColors $_22_ 0x000000 0xFFFFFF
  nsDialogs::CreateControl BUTTON 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000009|0x00002000 0 120u 90u 195u 10u $(LSTR_47)    ;  "Khởi động lại ngay"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push $(LSTR_47)    ;  "Khởi động lại ngay"
    ; Push 10u
    ; Push 195u
    ; Push 90u
    ; Push 120u
    ; Push 0
    ; Push 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000009|0x00002000
    ; Push BUTTON
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_25_
  SetCtlColors $_25_ 0x000000 0xFFFFFF
  nsDialogs::CreateControl BUTTON 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000009|0x00002000 0 120u 115u 195u 10u $(LSTR_48)    ;  "Tôi muốn khởi động lại sau"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push $(LSTR_48)    ;  "Tôi muốn khởi động lại sau"
    ; Push 10u
    ; Push 195u
    ; Push 115u
    ; Push 120u
    ; Push 0
    ; Push 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000009|0x00002000
    ; Push BUTTON
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_26_
  SetCtlColors $_26_ 0x000000 0xFFFFFF
  SendMessage $_25_ 0x00F1 1 0
  System::Call user32::SetFocus(p$_25_)
    ; Call Initialize_____Plugins
    ; AllowSkipFiles on
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push user32::SetFocus(p$_25_)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  Goto label_185
label_135:
  nsDialogs::CreateControl STATIC 0x40000000|0x10000000|0x04000000|0x00000100 0x00000020 120u 10u 195u 28u "Đã cài xong"
    ; Call Initialize_____Plugins
    ; AllowSkipFiles off
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push "Đã cài xong"
    ; Push 28u
    ; Push 195u
    ; Push 10u
    ; Push 120u
    ; Push 0x00000020
    ; Push 0x40000000|0x10000000|0x04000000|0x00000100
    ; Push STATIC
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_20_
  SetCtlColors $_20_ 0x000000 0xFFFFFF
  CreateFont $_21_ $(LSTR_45) 12 700    ;  "MS Shell Dlg"
  SendMessage $_20_ ${WM_SETFONT} $_21_ 0
  nsDialogs::CreateControl STATIC 0x40000000|0x10000000|0x04000000|0x00000100 0x00000020 120u 45u 195u 40u "Mở lại bất cứ lúc nào từ màn hình nền hoặc Start Menu.$\r$\n$\r$\nSổ lệnh của bạn nằm ở thư mục SoGiaoDich trong thư mục người dùng, gỡ phần mềm cũng không mất."
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push "Mở lại bất cứ lúc nào từ màn hình nền hoặc Start Menu.$\r$\n$\r$\nSổ lệnh của bạn nằm ở thư mục SoGiaoDich trong thư mục người dùng, gỡ phần mềm cũng không mất."
    ; Push 40u
    ; Push 195u
    ; Push 45u
    ; Push 120u
    ; Push 0x00000020
    ; Push 0x40000000|0x10000000|0x04000000|0x00000100
    ; Push STATIC
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_22_
  SetCtlColors $_22_ 0x000000 0xFFFFFF
  nsDialogs::CreateControl BUTTON 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000003|0x00002000 0 120u 90u 195u 10u "Mở Sổ giao dịch"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; Push "Mở Sổ giao dịch"
    ; Push 10u
    ; Push 195u
    ; Push 90u
    ; Push 120u
    ; Push 0
    ; Push 0x40000000|0x10000000|0x04000000|0x00010000|0x00000000|0x00000C00|0x00000003|0x00002000
    ; Push BUTTON
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll CreateControl
  Pop $_24_
  SetCtlColors $_24_ 0x000000 0xFFFFFF
  SendMessage $_24_ 0x00F1 1 0
  System::Call user32::SetFocus(p$_24_)
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push user32::SetFocus(p$_24_)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
label_185:
  Push $1
  System::Call *(i12,i0,p)p.r1
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push *(i12,i0,p)p.r1
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Call USER32::SystemParametersInfo(i0x42,i12,pr1,i0)
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push USER32::SystemParametersInfo(i0x42,i12,pr1,i0)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Call *$1(i,i.s)
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push *$1(i,i.s)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  Pop $_27_
  System::Free $1
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push $1
    ; CallInstDLL $PLUGINSDIR\System.dll Free
  Pop $1
  IntOp $_27_ $_27_ & 0x01
  IntCmp $_27_ 0 label_225
  System::Call "UXTHEME::SetWindowTheme(p$_25_,w$\" $\",w$\" $\")"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push "UXTHEME::SetWindowTheme(p$_25_,w$\" $\",w$\" $\")"
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Call "UXTHEME::SetWindowTheme(p$_26_,w$\" $\",w$\" $\")"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push "UXTHEME::SetWindowTheme(p$_26_,w$\" $\",w$\" $\")"
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Call "UXTHEME::SetWindowTheme(p$_24_,w$\" $\",w$\" $\")"
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push "UXTHEME::SetWindowTheme(p$_24_,w$\" $\",w$\" $\")"
    ; CallInstDLL $PLUGINSDIR\System.dll Call
label_225:
  Call func_22
  nsDialogs::Show
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\nsDialogs.dll
    ; SetDetailsPrint lastused
    ; CallInstDLL $PLUGINSDIR\nsDialogs.dll Show
  Call func_32
  IntCmp $_19_ 0 label_238
  System::Call gdi32::DeleteObject(ps) $_19_
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push $_19_
    ; Push gdi32::DeleteObject(ps)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
label_238:
FunctionEnd


Function func_239    ; Page 2, Leave
  IfRebootFlag 0 label_246
  SendMessage $_25_ 0x00F0 0 0 $_23_
  IntCmp $_23_ 1 0 label_245 label_245
  Reboot
    ; Quit
  Goto label_246
label_245:
  Return

label_246:
  SendMessage $_24_ 0x00F0 0 0 $_23_
  IntCmp $_23_ 1 0 label_249 label_249
  Exec $\"$INSTDIR\SoGiaoDich.exe$\"
label_249:
FunctionEnd


Function .onGUIInit
  GetDlgItem $_0_ $HWNDPARENT 1037
  CreateFont $_1_ $(LSTR_45) $(LSTR_49) 700    ;  "MS Shell Dlg" 8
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
  Call func_17
FunctionEnd


Function .onUserAbort
FunctionEnd


Function func_273
  IfFileExists $INSTDIR\SoGiaoDich.exe 0 label_288
  ClearErrors
  FileOpen $0 $INSTDIR\SoGiaoDich.exe a
  IfErrors 0 label_287
  MessageBox MB_OKCANCEL|MB_ICONINFORMATION "Sổ giao dịch đang mở. Bấm OK để đóng phần mềm rồi tiếp tục." /SD IDOK IDOK label_279
  Abort
label_279:
  nsExec::Exec "$\"$SYSDIR\taskkill.exe$\" /F /T /IM SoGiaoDich.exe"
    ; Call Initialize_____Plugins
    ; AllowSkipFiles on
    ; File $PLUGINSDIR\nsExec.dll
    ; SetDetailsPrint lastused
    ; Push "$\"$SYSDIR\taskkill.exe$\" /F /T /IM SoGiaoDich.exe"
    ; CallInstDLL $PLUGINSDIR\nsExec.dll Exec
  Pop $0
  Sleep 1200
  Goto label_288
label_287:
  FileClose $0
label_288:
FunctionEnd


Function .onInit
  System::Call kernel32::GetCurrentProcess()p.s
    ; Call Initialize_____Plugins
    ; AllowSkipFiles off
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push kernel32::GetCurrentProcess()p.s
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Call kernel32::IsWow64Process2(ps,*i0s,*i)
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push kernel32::IsWow64Process2(ps,*i0s,*i)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  Push |
  System::Call kernel32::IsWow64Process(p-1,*i0s)
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push kernel32::IsWow64Process(p-1,*i0s)
    ; CallInstDLL $PLUGINSDIR\System.dll Call
  System::Int64Op
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; CallInstDLL $PLUGINSDIR\System.dll Int64Op
  Pop $_27_
  StrCmp $_27_ 0 0 label_312
  Goto label_341
label_312:
  Call :label_314
  Goto label_339
label_314:
  StrCmp $_32_ "" label_316
  Return

label_316:
  Push $0
  GetLabelAddr ; !!!! Unknown Params:  "" "" 0 ProgramFilesDir 1006632961   ; 0 0 96 1 1460
  GetLabelAddr ; !!!! Unknown Params:  "" les 0 ProgramFilesDir 1040187394   ; 0 64 96 1 1471
  IntOp $_32_ $_32_ << 16
  IntOp $_33_ $0 & 2
  IntOp $_33_ $_33_ << 29
  IntCmp $_33_ 0 label_327
  IntCmpU 0x06000000 $_32_ 0 0 label_326
  IntCmpU 0x09000000 $_32_ label_326 label_326
  IntOp $_32_ $_32_ | 0x00000001
label_326:
  Goto label_329
label_327:
  IntCmp $_32_ 0x05020000 0 label_329 label_329
  StrCpy $_32_ 0x05010000
label_329:
  IntCmp $0 0 label_332
  IntOp $_33_ $_33_ | 0x80000000
  IntOp $_32_ $_32_ | 0x80000000
label_332:
  GetLabelAddr ; !!!! Unknown Params:  "" "" 0 ProgramFilesDir 939524100   ; 0 0 96 1 1554
  IntOp $_33_ $_33_ | $0
  GetLabelAddr ; !!!! Unknown Params:  "" "" 0 ProgramFilesDir 1023410177   ; 0 0 96 1 1564
  IntOp $0 $0 << 16
  IntOp $_33_ $_33_ | $0
  Pop $0
  Return

label_339:
  IntOp $_27_ $_32_ & 0x7FFFFFFF
  IntCmp $_27_ 0x0A000000 label_343 0 label_343
label_341:
  MessageBox MB_OK|MB_ICONSTOP "Phần mềm cần Windows 10 hoặc 11 bản 64-bit." /SD IDOK
  Abort
label_343:
  Call func_273
FunctionEnd


Section ; Section_0
  ; AddSize 382835
  SetShellVarContext current
  SetOutPath $INSTDIR
  IfFileExists $INSTDIR\SoGiaoDich.exe 0 label_349
  RMDir /r $INSTDIR\resources
label_349:
  StrCpy $_OUTDIR $OUTDIR
  SetOverwrite on
  AllowSkipFiles on
  File LICENSE
  File LICENSES.chromium.html
  File SoGiaoDich.exe
  File chrome_100_percent.pak
  File chrome_200_percent.pak
  File d3dcompiler_47.dll
  File dxcompiler.dll
  File electron_wer.dll
  File ffmpeg.dll
  File icudtl.dat
  File resources.pak
  File snapshot_blob.bin
  File v8_context_snapshot.bin
  File version
  File vk_swiftshader.dll
  File vk_swiftshader_icd.json
  File vulkan-1.dll
  SetOutPath $_OUTDIR\locales
  File en-US.pak
  File vi.pak
  SetOutPath $_OUTDIR\resources
  SetOutPath $_OUTDIR\resources\app
  File cho.html
  File icon.ico
  File icon.png
  File loi.html
  File loi.js
  File main.js
  File package.json
  File preload.js
  SetOutPath $_OUTDIR\resources\python
  File LICENSE.txt
  File python.exe
  File python3.dll
  File python312.dll
  File pythonw.exe
  File vcruntime140.dll
  File vcruntime140_1.dll
  SetOutPath $_OUTDIR\resources\python\DLLs
  File _asyncio.pyd
  File _bz2.pyd
  File _ctypes.pyd
  File _decimal.pyd
  File _elementtree.pyd
  File _hashlib.pyd
  File _lzma.pyd
  File _multiprocessing.pyd
  File _overlapped.pyd
  File _queue.pyd
  File _socket.pyd
  File _sqlite3.pyd
  File _ssl.pyd
  File _uuid.pyd
  File _wmi.pyd
  File _zoneinfo.pyd
  File libcrypto-3-x64.dll
  File libffi-8.dll
  File libssl-3-x64.dll
  File pyexpat.pyd
  File select.pyd
  File sqlite3.dll
  File unicodedata.pyd
  File winsound.pyd
  SetOutPath $_OUTDIR\resources\python\Lib
  File EXTERNALLY-MANAGED
  File __future__.py
  File __hello__.py
  File _aix_support.py
  File _collections_abc.py
  File _compat_pickle.py
  File _compression.py
  File _markupbase.py
  File _osx_support.py
  File _py_abc.py
  File _pydatetime.py
  File _pydecimal.py
  File _pyio.py
  File _pylong.py
  File _sitebuiltins.py
  File _strptime.py
  File _threading_local.py
  File _weakrefset.py
  File abc.py
  File aifc.py
  File antigravity.py
  File argparse.py
  File ast.py
  File base64.py
  File bdb.py
  File bisect.py
  File bz2.py
  File cProfile.py
  File calendar.py
  File cgi.py
  File cgitb.py
  File chunk.py
  File cmd.py
  File code.py
  File codecs.py
  File codeop.py
  File colorsys.py
  File compileall.py
  File configparser.py
  File contextlib.py
  File contextvars.py
  File copy.py
  File copyreg.py
  File crypt.py
  File csv.py
  File dataclasses.py
  File datetime.py
  File decimal.py
  File difflib.py
  File dis.py
  File doctest.py
  File enum.py
  File filecmp.py
  File fileinput.py
  File fnmatch.py
  File fractions.py
  File ftplib.py
  File functools.py
  File genericpath.py
  File getopt.py
  File getpass.py
  File gettext.py
  File glob.py
  File graphlib.py
  File gzip.py
  File hashlib.py
  File heapq.py
  File hmac.py
  File imaplib.py
  File imghdr.py
  File inspect.py
  File io.py
  File ipaddress.py
  File keyword.py
  File linecache.py
  File locale.py
  File lzma.py
  File mailbox.py
  File mailcap.py
  File mimetypes.py
  File modulefinder.py
  File netrc.py
  File nntplib.py
  File ntpath.py
  File nturl2path.py
  File numbers.py
  File opcode.py
  File operator.py
  File optparse.py
  File os.py
  File pathlib.py
  File pdb.py
  File pickle.py
  File pickletools.py
  File pipes.py
  File pkgutil.py
  File platform.py
  File plistlib.py
  File poplib.py
  File posixpath.py
  File pprint.py
  File profile.py
  File pstats.py
  File pty.py
  File py_compile.py
  File pyclbr.py
  File pydoc.py
  File queue.py
  File quopri.py
  File random.py
  File reprlib.py
  File rlcompleter.py
  File runpy.py
  File sched.py
  File secrets.py
  File selectors.py
  File shelve.py
  File shlex.py
  File shutil.py
  File signal.py
  File site.py
  File smtplib.py
  File sndhdr.py
  File socket.py
  File socketserver.py
  File sre_compile.py
  File sre_constants.py
  File sre_parse.py
  File ssl.py
  File stat.py
  File statistics.py
  File string.py
  File stringprep.py
  File struct.py
  File subprocess.py
  File sunau.py
  File symtable.py
  File sysconfig.py
  File tabnanny.py
  File tarfile.py
  File telnetlib.py
  File tempfile.py
  File textwrap.py
  File this.py
  File threading.py
  File timeit.py
  File token.py
  File tokenize.py
  File trace.py
  File traceback.py
  File tracemalloc.py
  File tty.py
  File turtle.py
  File types.py
  File typing.py
  File uu.py
  File uuid.py
  File warnings.py
  File wave.py
  File weakref.py
  File webbrowser.py
  File xdrlib.py
  File zipapp.py
  File zipimport.py
  SetOutPath $_OUTDIR\resources\python\Lib\__phello__
  File __init__.py
  File spam.py
  SetOutPath $_OUTDIR\resources\python\Lib\__phello__\ham
  File __init__.py
  File eggs.py
  SetOutPath $_OUTDIR\resources\python\Lib\asyncio
  File __init__.py
  File __main__.py
  File base_events.py
  File base_futures.py
  File base_subprocess.py
  File base_tasks.py
  File constants.py
  File coroutines.py
  File events.py
  File exceptions.py
  File format_helpers.py
  File futures.py
  File locks.py
  File log.py
  File mixins.py
  File proactor_events.py
  File protocols.py
  File queues.py
  File runners.py
  File selector_events.py
  File sslproto.py
  File staggered.py
  File streams.py
  File subprocess.py
  File taskgroups.py
  File tasks.py
  File threads.py
  File timeouts.py
  File transports.py
  File trsock.py
  File unix_events.py
  File windows_events.py
  File windows_utils.py
  SetOutPath $_OUTDIR\resources\python\Lib\collections
  File __init__.py
  File abc.py
  SetOutPath $_OUTDIR\resources\python\Lib\concurrent
  File __init__.py
  SetOutPath $_OUTDIR\resources\python\Lib\concurrent\futures
  File __init__.py
  File _base.py
  File process.py
  File thread.py
  SetOutPath $_OUTDIR\resources\python\Lib\ctypes
  File __init__.py
  File _aix.py
  File _endian.py
  File util.py
  File wintypes.py
  SetOutPath $_OUTDIR\resources\python\Lib\ctypes\macholib
  File README.ctypes
  File __init__.py
  File dyld.py
  File dylib.py
  File fetch_macholib
  File fetch_macholib.bat
  File framework.py
  SetOutPath $_OUTDIR\resources\python\Lib\email
  File __init__.py
  File _encoded_words.py
  File _header_value_parser.py
  File _parseaddr.py
  File _policybase.py
  File architecture.rst
  File base64mime.py
  File charset.py
  File contentmanager.py
  File encoders.py
  File errors.py
  File feedparser.py
  File generator.py
  File header.py
  File headerregistry.py
  File iterators.py
  File message.py
  File parser.py
  File policy.py
  File quoprimime.py
  File utils.py
  SetOutPath $_OUTDIR\resources\python\Lib\email\mime
  File __init__.py
  File application.py
  File audio.py
  File base.py
  File image.py
  File message.py
  File multipart.py
  File nonmultipart.py
  File text.py
  SetOutPath $_OUTDIR\resources\python\Lib\encodings
  File __init__.py
  File aliases.py
  File ascii.py
  File base64_codec.py
  File big5.py
  File big5hkscs.py
  File bz2_codec.py
  File charmap.py
  File cp037.py
  File cp1006.py
  File cp1026.py
  File cp1125.py
  File cp1140.py
  File cp1250.py
  File cp1251.py
  File cp1252.py
  File cp1253.py
  File cp1254.py
  File cp1255.py
  File cp1256.py
  File cp1257.py
  File cp1258.py
  File cp273.py
  File cp424.py
  File cp437.py
  File cp500.py
  File cp720.py
  File cp737.py
  File cp775.py
  File cp850.py
  File cp852.py
  File cp855.py
  File cp856.py
  File cp857.py
  File cp858.py
  File cp860.py
  File cp861.py
  File cp862.py
  File cp863.py
  File cp864.py
  File cp865.py
  File cp866.py
  File cp869.py
  File cp874.py
  File cp875.py
  File cp932.py
  File cp949.py
  File cp950.py
  File euc_jis_2004.py
  File euc_jisx0213.py
  File euc_jp.py
  File euc_kr.py
  File gb18030.py
  File gb2312.py
  File gbk.py
  File hex_codec.py
  File hp_roman8.py
  File hz.py
  File idna.py
  File iso2022_jp.py
  File iso2022_jp_1.py
  File iso2022_jp_2.py
  File iso2022_jp_2004.py
  File iso2022_jp_3.py
  File iso2022_jp_ext.py
  File iso2022_kr.py
  File iso8859_1.py
  File iso8859_10.py
  File iso8859_11.py
  File iso8859_13.py
  File iso8859_14.py
  File iso8859_15.py
  File iso8859_16.py
  File iso8859_2.py
  File iso8859_3.py
  File iso8859_4.py
  File iso8859_5.py
  File iso8859_6.py
  File iso8859_7.py
  File iso8859_8.py
  File iso8859_9.py
  File johab.py
  File koi8_r.py
  File koi8_t.py
  File koi8_u.py
  File kz1048.py
  File latin_1.py
  File mac_arabic.py
  File mac_croatian.py
  File mac_cyrillic.py
  File mac_farsi.py
  File mac_greek.py
  File mac_iceland.py
  File mac_latin2.py
  File mac_roman.py
  File mac_romanian.py
  File mac_turkish.py
  File mbcs.py
  File oem.py
  File palmos.py
  File ptcp154.py
  File punycode.py
  File quopri_codec.py
  File raw_unicode_escape.py
  File rot_13.py
  File shift_jis.py
  File shift_jis_2004.py
  File shift_jisx0213.py
  File tis_620.py
  File undefined.py
  File unicode_escape.py
  File utf_16.py
  File utf_16_be.py
  File utf_16_le.py
  File utf_32.py
  File utf_32_be.py
  File utf_32_le.py
  File utf_7.py
  File utf_8.py
  File utf_8_sig.py
  File uu_codec.py
  File zlib_codec.py
  SetOutPath $_OUTDIR\resources\python\Lib\html
  File __init__.py
  File entities.py
  File parser.py
  SetOutPath $_OUTDIR\resources\python\Lib\http
  File __init__.py
  File client.py
  File cookiejar.py
  File cookies.py
  File server.py
  SetOutPath $_OUTDIR\resources\python\Lib\importlib
  File __init__.py
  File _abc.py
  File _bootstrap.py
  File _bootstrap_external.py
  File abc.py
  File machinery.py
  File readers.py
  File simple.py
  File util.py
  SetOutPath $_OUTDIR\resources\python\Lib\importlib\metadata
  File __init__.py
  File _adapters.py
  File _collections.py
  File _functools.py
  File _itertools.py
  File _meta.py
  File _text.py
  SetOutPath $_OUTDIR\resources\python\Lib\importlib\resources
  File __init__.py
  File _adapters.py
  File _common.py
  File _itertools.py
  File _legacy.py
  File abc.py
  File readers.py
  File simple.py
  SetOutPath $_OUTDIR\resources\python\Lib\json
  File __init__.py
  File decoder.py
  File encoder.py
  File scanner.py
  File tool.py
  SetOutPath $_OUTDIR\resources\python\Lib\logging
  File __init__.py
  File config.py
  File handlers.py
  SetOutPath $_OUTDIR\resources\python\Lib\multiprocessing
  File __init__.py
  File connection.py
  File context.py
  File forkserver.py
  File heap.py
  File managers.py
  File pool.py
  File popen_fork.py
  File popen_forkserver.py
  File popen_spawn_posix.py
  File popen_spawn_win32.py
  File process.py
  File queues.py
  File reduction.py
  File resource_sharer.py
  File resource_tracker.py
  File shared_memory.py
  File sharedctypes.py
  File spawn.py
  File synchronize.py
  File util.py
  SetOutPath $_OUTDIR\resources\python\Lib\multiprocessing\dummy
  File __init__.py
  File connection.py
  SetOutPath $_OUTDIR\resources\python\Lib\re
  File __init__.py
  File _casefix.py
  File _compiler.py
  File _constants.py
  File _parser.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\certifi
  File __init__.py
  File __main__.py
  File cacert.pem
  File core.py
  File py.typed
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\certifi\tests
  File __init__.py
  File test_certify.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\certifi-2026.11.20.dist-info
  File METADATA
  File RECORD
  File WHEEL
  File top_level.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\certifi-2026.11.20.dist-info\licenses
  File LICENSE
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy
  File __config__.py
  File __init__.cython-30.pxd
  File __init__.pxd
  File __init__.py
  File _array_api_info.py
  File _configtool.py
  File _distributor_init.py
  File _expired_attrs_2_0.py
  File _globals.py
  File _pytesttester.py
  File conftest.py
  File dtypes.py
  File exceptions.py
  File matlib.py
  File py.typed
  File version.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\_core
  File __init__.py
  File _add_newdocs.py
  File _add_newdocs_scalars.py
  File _asarray.py
  File _dtype.py
  File _dtype_ctypes.py
  File _exceptions.py
  File _internal.py
  File _methods.py
  File _multiarray_tests.cp312-win_amd64.pyd
  File _multiarray_umath.cp312-win_amd64.pyd
  File _operand_flag_tests.cp312-win_amd64.pyd
  File _rational_tests.cp312-win_amd64.pyd
  File _simd.cp312-win_amd64.pyd
  File _string_helpers.py
  File _struct_ufunc_tests.cp312-win_amd64.pyd
  File _type_aliases.py
  File _ufunc_config.py
  File _umath_tests.cp312-win_amd64.pyd
  File arrayprint.py
  File cversions.py
  File defchararray.py
  File einsumfunc.py
  File fromnumeric.py
  File function_base.py
  File getlimits.py
  File memmap.py
  File multiarray.py
  File numeric.py
  File numerictypes.py
  File overrides.py
  File printoptions.py
  File records.py
  File shape_base.py
  File strings.py
  File umath.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\_pyinstaller
  File __init__.py
  File hook-numpy.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\_pyinstaller\tests
  File __init__.py
  File pyinstaller-smoke.py
  File test_pyinstaller.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\_typing
  File __init__.py
  File _add_docstring.py
  File _array_like.py
  File _char_codes.py
  File _dtype_like.py
  File _extended_precision.py
  File _nbit.py
  File _nbit_base.py
  File _nested_sequence.py
  File _scalars.py
  File _shape.py
  File _ufunc.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\_utils
  File __init__.py
  File _conversions.py
  File _inspect.py
  File _pep440.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\char
  File __init__.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\core
  File __init__.py
  File _dtype.py
  File _dtype_ctypes.py
  File _internal.py
  File _multiarray_umath.py
  File _utils.py
  File arrayprint.py
  File defchararray.py
  File einsumfunc.py
  File fromnumeric.py
  File function_base.py
  File getlimits.py
  File multiarray.py
  File numeric.py
  File numerictypes.py
  File overrides.py
  File records.py
  File shape_base.py
  File umath.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\ctypeslib
  File __init__.py
  File _ctypeslib.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\doc
  File ufuncs.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\fft
  File __init__.py
  File _helper.py
  File _pocketfft.py
  File _pocketfft_umath.cp312-win_amd64.pyd
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\lib
  File __init__.py
  File _array_utils_impl.py
  File _arraypad_impl.py
  File _arraysetops_impl.py
  File _arrayterator_impl.py
  File _datasource.py
  File _format_impl.py
  File _function_base_impl.py
  File _histograms_impl.py
  File _index_tricks_impl.py
  File _iotools.py
  File _nanfunctions_impl.py
  File _npyio_impl.py
  File _polynomial_impl.py
  File _scimath_impl.py
  File _shape_base_impl.py
  File _stride_tricks_impl.py
  File _twodim_base_impl.py
  File _type_check_impl.py
  File _ufunclike_impl.py
  File _user_array_impl.py
  File _utils_impl.py
  File _version.py
  File array_utils.py
  File format.py
  File introspect.py
  File mixins.py
  File npyio.py
  File recfunctions.py
  File scimath.py
  File stride_tricks.py
  File user_array.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\linalg
  File __init__.py
  File _linalg.py
  File _umath_linalg.cp312-win_amd64.pyd
  File lapack_lite.cp312-win_amd64.pyd
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\ma
  File API_CHANGES.txt
  File LICENSE
  File README.rst
  File __init__.py
  File core.py
  File extras.py
  File mrecords.py
  File testutils.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\matrixlib
  File __init__.py
  File defmatrix.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\polynomial
  File __init__.py
  File _polybase.py
  File chebyshev.py
  File hermite.py
  File hermite_e.py
  File laguerre.py
  File legendre.py
  File polynomial.py
  File polyutils.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\random
  File LICENSE.md
  File __init__.pxd
  File __init__.py
  File _bounded_integers.cp312-win_amd64.pyd
  File _bounded_integers.pxd
  File _common.cp312-win_amd64.pyd
  File _common.pxd
  File _generator.cp312-win_amd64.pyd
  File _mt19937.cp312-win_amd64.pyd
  File _pcg64.cp312-win_amd64.pyd
  File _philox.cp312-win_amd64.pyd
  File _pickle.py
  File _sfc64.cp312-win_amd64.pyd
  File bit_generator.cp312-win_amd64.pyd
  File bit_generator.pxd
  File c_distributions.pxd
  File mtrand.cp312-win_amd64.pyd
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\random\_examples
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\random\_examples\cffi
  File extending.py
  File parse.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\random\_examples\cython
  File extending.pyx
  File extending_distributions.pyx
  File meson.build
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\random\_examples\numba
  File extending.py
  File extending_distributions.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\rec
  File __init__.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\strings
  File __init__.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\testing
  File __init__.py
  File overrides.py
  File print_coercion_tables.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\testing\_private
  File __init__.py
  File extbuild.py
  File utils.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy\typing
  File __init__.py
  File mypy_plugin.py
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info
  File DELVEWHEEL
  File METADATA
  File RECORD
  File WHEEL
  File entry_points.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses
  File LICENSE.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\include
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\include\numpy
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\include\numpy\libdivide
  File LICENSE.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\common
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\common\pythoncapi-compat
  File COPYING
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\highway
  File LICENSE
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\multiarray
  File dragon4_LICENSE.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\npysort
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\npysort\x86-simd-sort
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\umath
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\_core\src\umath\svml
  File LICENSE
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\fft
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\fft\pocketfft
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\linalg
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\linalg\lapack_lite
  File LICENSE.txt
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\ma
  File LICENSE
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\distributions
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\mt19937
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\pcg64
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\philox
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\sfc64
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy-2.5.5.dist-info\licenses\numpy\random\src\splitmix64
  File LICENSE.md
  SetOutPath $_OUTDIR\resources\python\Lib\site-packages\numpy.libs
  File libscipy_openblas64_-4e39871015dc1470c682dc512497ee22.dll
  File msvcp140-a4c2229bdc2a2a630acdc095b4d86008.dll
  SetOutPath $_OUTDIR\resources\python\Lib\sqlite3
  File __init__.py
  File __main__.py
  File dbapi2.py
  File dump.py
  SetOutPath $_OUTDIR\resources\python\Lib\tomllib
  File __init__.py
  File _parser.py
  File _re.py
  File _types.py
  SetOutPath $_OUTDIR\resources\python\Lib\urllib
  File __init__.py
  File error.py
  File parse.py
  File request.py
  File response.py
  File robotparser.py
  SetOutPath $_OUTDIR\resources\python\Lib\xml
  File __init__.py
  SetOutPath $_OUTDIR\resources\python\Lib\xml\dom
  File NodeFilter.py
  File __init__.py
  File domreg.py
  File expatbuilder.py
  File minicompat.py
  File minidom.py
  File pulldom.py
  File xmlbuilder.py
  SetOutPath $_OUTDIR\resources\python\Lib\xml\etree
  File ElementInclude.py
  File ElementPath.py
  File ElementTree.py
  File __init__.py
  File cElementTree.py
  SetOutPath $_OUTDIR\resources\python\Lib\xml\parsers
  File __init__.py
  File expat.py
  SetOutPath $_OUTDIR\resources\python\Lib\xml\sax
  File __init__.py
  File _exceptions.py
  File expatreader.py
  File handler.py
  File saxutils.py
  File xmlreader.py
  SetOutPath $_OUTDIR\resources\python\Lib\xmlrpc
  File __init__.py
  File client.py
  File server.py
  SetOutPath $_OUTDIR\resources\python\Lib\zipfile
  File __init__.py
  File __main__.py
  SetOutPath $_OUTDIR\resources\python\Lib\zipfile\_path
  File __init__.py
  File glob.py
  SetOutPath $_OUTDIR\resources\python\Lib\zoneinfo
  File __init__.py
  File _common.py
  File _tzpath.py
  File _zoneinfo.py
  SetOutPath $_OUTDIR\resources\server
  File app.py
  SetOutPath $_OUTDIR\resources\server\core
  File arena.py
  File board.py
  File bots.py
  File bus.py
  File candles.py
  File coach.py
  File daily.py
  File db.py
  File diary.py
  File facts.py
  File fmt.py
  File forum.py
  File guard.py
  File info.py
  File lab.py
  File learn.py
  File ledger.py
  File live.py
  File llm.py
  File macro.py
  File market.py
  File news.py
  File newsroom.py
  File outlook.py
  File peers.py
  File phone.py
  File play.py
  File practice.py
  File pressure.py
  File risk.py
  File secret.py
  File service.py
  File sheet.py
  File signals.py
  File tidy.py
  File today.py
  File vault.py
  SetOutPath $_OUTDIR\resources\server\core\ml
  File __init__.py
  File bot.py
  File brain.py
  File fan.py
  File features.py
  File former.py
  File ho-so.json
  File mo-hinh.npz
  File nen.json
  File nen.npz
  File nen.py
  File tien-le.npz
  File trees.py
  File trend.py
  SetOutPath $_OUTDIR\resources\server\web
  File ai.js
  File app.js
  File app.webmanifest
  File board.js
  File bots.js
  File cal.js
  File card.js
  File charts.js
  File fan.js
  File field.js
  File find.js
  File forms.js
  File forum.js
  File ghep.html
  File ghep.js
  File glyph.js
  File heat.js
  File history.js
  File home.js
  File icon.png
  File icon.svg
  File index.html
  File lab.js
  File learn.js
  File lessons.js
  File lib.js
  File live.js
  File meet.js
  File mini.html
  File mini.js
  File news.js
  File place.js
  File play.js
  File press.js
  File recap.js
  File risk.js
  File session.js
  File settings.js
  File streak.js
  File style.css
  File tabs.js
  File theme.js
  File trend.js
  File views.js
  File voice.js
  File wall.js
  File words.js
  File zone.js
  SetOutPath $_OUTDIR\resources\server\web\fonts
  File LICENSE.txt
  File encode-sans-latin.woff2
  File encode-sans-vietnamese.woff2
  SetOutPath $_OUTDIR\resources\server\web\vendor
  File lightweight-charts.LICENSE.txt
  File lightweight-charts.js
  File qrcode.LICENSE.txt
  File qrcode.js
  SetOutPath $_OUTDIR
  WriteUninstaller "$INSTDIR\Go cai dat.exe" ;  "$INSTDIR\$INSTDIR\Go cai dat.exe"    ; !!! ERROR: SKIP possible BadCmd
  CreateShortCut "$SMPROGRAMS\Sổ giao dịch.lnk" $INSTDIR\SoGiaoDich.exe "" $INSTDIR\SoGiaoDich.exe
  CreateShortCut "$DESKTOP\Sổ giao dịch.lnk" $INSTDIR\SoGiaoDich.exe "" $INSTDIR\SoGiaoDich.exe
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich DisplayName "Sổ giao dịch"
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich DisplayVersion 2.5.0
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich DisplayIcon $INSTDIR\SoGiaoDich.exe,0
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich InstallLocation $INSTDIR
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich UninstallString "$\"$INSTDIR\Go cai dat.exe$\""
  WriteRegStr HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich QuietUninstallString "$\"$INSTDIR\Go cai dat.exe$\" /S"
  WriteRegDWORD HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich NoModify 1
  WriteRegDWORD HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich NoRepair 1
  Push $INSTDIR
  Push /S=0K
  Call :label_1349
  Goto label_1563
label_1349:
  Exch $1
    ; Push $1
    ; Exch
    ; Pop $1
  Exch
  Exch $0
    ; Push $0
    ; Exch
    ; Pop $0
  Exch
  Push $2
  Push $3
  Push $4
  Push $5
  Push $6
  Push $7
  Push $8
  Push $9
  Push $R3
  Push $R4
  Push $R5
  Push $R6
  Push $R7
  Push $R8
  Push $R9
  ClearErrors
label_1373:
  StrCpy $R9 $0 1 -1
  StrCmp $R9 \ 0 label_1377
  StrCpy $0 $0 -1
  Goto label_1373
label_1377:
  IfFileExists $0\*.* 0 label_1532
  StrCpy $3 ""
  StrCpy $4 ""
  StrCpy $5 ""
  StrCpy $6 ""
  StrCpy $8 0
  StrCpy $R3 ""
  StrCpy $R4 ""
  StrCpy $R5 ""
label_1386:
  StrCpy $R9 $1 1
  StrCpy $1 $1 "" 1
  StrCmp $R9 " " label_1386
  StrCmp $R9 "" label_1416
  StrCmp $R9 / 0 label_1386
  StrCpy $9 -1
label_1392:
  IntOp $9 $9 + 1
  StrCpy $R9 $1 1 $9
  StrCmp $R9 "" label_1396
  StrCmp $R9 / 0 label_1392
label_1396:
  StrCpy $8 $1 $9
  StrCpy $8 $8 "" 2
label_1398:
  StrCpy $R9 $8 "" -1
  StrCmp $R9 " " 0 label_1402
  StrCpy $8 $8 -1
  Goto label_1398
label_1402:
  StrCpy $R9 $1 2
  StrCpy $1 $1 "" $9
  StrCmp $R9 M= 0 label_1407
  StrCpy $4 $8
  Goto label_1386
label_1407:
  StrCmp $R9 S= 0 label_1410
  StrCpy $6 $8
  Goto label_1386
label_1410:
  StrCmp $R9 G= 0 label_1532
  StrCpy $7 $8
  StrCmp $7 "" label_1415
  StrCmp $7 1 label_1415
  StrCmp $7 0 0 label_1532
label_1415:
  Goto label_1386
label_1416:
  StrCmp $6 "" label_1446
  StrCpy $9 0
label_1418:
  StrCpy $R9 $6 1 $9
  StrCmp $R9 "" label_1423
  StrCmp $R9 : label_1423
  IntOp $9 $9 + 1
  Goto label_1418
label_1423:
  StrCpy $5 $6 $9
  IntOp $9 $9 + 1
  StrCpy $1 $6 1 -1
  StrCpy $6 $6 -1 $9
  StrCmp $5 "" label_1429
  IntOp $5 $5 + 0
label_1429:
  StrCmp $6 "" label_1431
  IntOp $6 $6 + 0
label_1431:
  StrCmp $1 B 0 label_1435
  StrCpy $1 1
  StrCpy $2 bytes
  Goto label_1446
label_1435:
  StrCmp $1 K 0 label_1439
  StrCpy $1 1024
  StrCpy $2 Kb
  Goto label_1446
label_1439:
  StrCmp $1 M 0 label_1443
  StrCpy $1 1048576
  StrCpy $2 Mb
  Goto label_1446
label_1443:
  StrCmp $1 G 0 label_1532
  StrCpy $1 1073741824
  StrCpy $2 Gb
label_1446:
  StrCmp $4 "" 0 label_1448
  StrCpy $4 *.*
label_1448:
  StrCmp $7 "" 0 label_1450
  StrCpy $7 1
label_1450:
  StrCpy $8 1
  Push $0
  SetDetailsPrint textonly
label_1453:
  IntOp $8 $8 - 1
  Pop $R8
  FindFirst $0 $R7 $R8\$4
  IfErrors label_1491
  StrCmp $R7 . 0 label_1464
  FindNext $0 $R7
  StrCmp $R7 .. 0 label_1464
  FindNext $0 $R7
  IfErrors 0 label_1464
  FindClose $0
  Goto label_1491
label_1464:
  IfFileExists $R8\$R7\*.* 0 label_1467
  IntOp $R5 $R5 + 1
  Goto label_1488
label_1467:
  StrCpy $R6 0
  StrCmp $5$6 "" 0 label_1471
  IntOp $R4 $R4 + 1
  Goto label_1488
label_1471:
  FileOpen $9 $R8\$R7 r
  IfErrors label_1475
  FileSeek $9 0 END $R6
  FileClose $9
label_1475:
  StrCmp $5 "" label_1477
  IntCmp $R6 $5 0 label_1488
label_1477:
  StrCmp $6 "" label_1479
  IntCmp $R6 $6 0 0 label_1488
label_1479:
  IntOp $R4 $R4 + 1
  System::Int64Op $R3 + $R6
    ; Call Initialize_____Plugins
    ; SetOverwrite off
    ; AllowSkipFiles off
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push $R6
    ; Push +
    ; Push $R3
    ; CallInstDLL $PLUGINSDIR\System.dll Int64Op
  Pop $R3
label_1488:
  FindNext $0 $R7
  IfErrors 0 label_1464
  FindClose $0
label_1491:
  StrCmp $5$6 "" label_1502
  System::Int64Op $R3 / $1
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push $1
    ; Push /
    ; Push $R3
    ; CallInstDLL $PLUGINSDIR\System.dll Int64Op
  Pop $9
  DetailPrint "Size:$9 $2  Files:$R4  Folders:$R5"
  Goto label_1503
label_1502:
  DetailPrint "Files:$R4  Folders:$R5"
label_1503:
  StrCmp $7 0 label_1519
  FindFirst $0 $R7 $R8\*.*
  StrCmp $R7 . 0 label_1512
  FindNext $0 $R7
  StrCmp $R7 .. 0 label_1512
  FindNext $0 $R7
  IfErrors 0 label_1512
  FindClose $0
  StrCmp $8 0 label_1519 label_1453
label_1512:
  IfFileExists $R8\$R7\*.* 0 label_1515
  Push $R8\$R7
  IntOp $8 $8 + 1
label_1515:
  FindNext $0 $R7
  IfErrors 0 label_1512
  FindClose $0
  StrCmp $8 0 label_1519 label_1453
label_1519:
  StrCmp $R3 "" label_1528
  System::Int64Op $R3 / $1
    ; Call Initialize_____Plugins
    ; File $PLUGINSDIR\System.dll
    ; SetDetailsPrint lastused
    ; Push $1
    ; Push /
    ; Push $R3
    ; CallInstDLL $PLUGINSDIR\System.dll Int64Op
  Pop $R3
label_1528:
  StrCpy $2 $R4
  StrCpy $1 $R5
  StrCpy $0 $R3
  Goto label_1536
label_1532:
  SetErrors
  StrCpy $0 ""
  StrCpy $1 ""
  StrCpy $2 ""
label_1536:
  SetDetailsPrint both
  Pop $R9
  Pop $R8
  Pop $R7
  Pop $R6
  Pop $R5
  Pop $R4
  Pop $R3
  Pop $9
  Pop $8
  Pop $7
  Pop $6
  Pop $5
  Pop $4
  Pop $3
  Exch $2
    ; Push $2
    ; Exch
    ; Pop $2
  Exch
  Exch $1
    ; Push $1
    ; Exch
    ; Pop $1
  Exch 2
  Exch $0
    ; Push $0
    ; Exch
    ; Pop $0
  Return

label_1563:
  Pop $0
  Pop $1
  Pop $2
  IntFmt $0 0x%08X $0
  WriteRegDWORD HKCU Software\Microsoft\Windows\CurrentVersion\Uninstall\SoGiaoDich EstimatedSize $0
SectionEnd


/*
Function Initialize_____Plugins
  SetDetailsPrint lastused
  StrCmp $PLUGINSDIR "" 0 label_1579
  Push $0
  SetErrors
  GetTempFileName $0
  Delete $0
  CreateDirectory $0 ; !!!! Unknown Params:  $0 "" ProgramFilesDir   ; 1457 0 1
  IfErrors label_1580
  StrCpy $PLUGINSDIR $0
  Pop $0
label_1579:
  Return

label_1580:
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
