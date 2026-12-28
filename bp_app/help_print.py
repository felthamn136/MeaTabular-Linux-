"""Windows printing for the page images in the offline user guide."""

import ctypes
import io
import sys
import zipfile
from ctypes import wintypes
from dataclasses import dataclass

from PIL import Image, ImageWin


PD_PAGENUMS = 0x00000002
PD_NOSELECTION = 0x00000004
PD_RETURNDC = 0x00000100
PD_USEDEVMODECOPIESANDCOLLATE = 0x00040000
PD_HIDEPRINTTOFILE = 0x00100000


class PrintDialog(ctypes.Structure):
    _fields_ = [
        ("lStructSize", wintypes.DWORD),
        ("hwndOwner", wintypes.HWND),
        ("hDevMode", wintypes.HGLOBAL),
        ("hDevNames", wintypes.HGLOBAL),
        ("hDC", wintypes.HDC),
        ("Flags", wintypes.DWORD),
        ("nFromPage", wintypes.WORD),
        ("nToPage", wintypes.WORD),
        ("nMinPage", wintypes.WORD),
        ("nMaxPage", wintypes.WORD),
        ("nCopies", wintypes.WORD),
        ("hInstance", wintypes.HINSTANCE),
        ("lCustData", wintypes.LPARAM),
        ("lpfnPrintHook", ctypes.c_void_p),
        ("lpfnSetupHook", ctypes.c_void_p),
        ("lpPrintTemplateName", wintypes.LPCWSTR),
        ("lpSetupTemplateName", wintypes.LPCWSTR),
        ("hPrintTemplate", wintypes.HGLOBAL),
        ("hSetupTemplate", wintypes.HGLOBAL),
    ]


class DocumentInfo(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_int),
        ("lpszDocName", wintypes.LPCWSTR),
        ("lpszOutput", wintypes.LPCWSTR),
        ("lpszDatatype", wintypes.LPCWSTR),
        ("fwType", wintypes.DWORD),
    ]


@dataclass(frozen=True)
class PrintSelection:
    dc: int
    first_page: int
    last_page: int


def _windows_libraries():
    if sys.platform != "win32":
        raise RuntimeError("Printing the user guide is currently supported on Windows only.")
    dialog = ctypes.WinDLL("comdlg32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    gdi = ctypes.WinDLL("gdi32", use_last_error=True)
    dialog.PrintDlgW.argtypes = [ctypes.POINTER(PrintDialog)]
    dialog.PrintDlgW.restype = wintypes.BOOL
    dialog.CommDlgExtendedError.restype = wintypes.DWORD
    kernel.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalFree.restype = wintypes.HGLOBAL
    gdi.DeleteDC.argtypes = [wintypes.HDC]
    gdi.DeleteDC.restype = wintypes.BOOL
    gdi.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]
    gdi.GetDeviceCaps.restype = ctypes.c_int
    gdi.StartDocW.argtypes = [wintypes.HDC, ctypes.POINTER(DocumentInfo)]
    gdi.StartDocW.restype = ctypes.c_int
    for name in ("StartPage", "EndPage", "EndDoc", "AbortDoc"):
        function = getattr(gdi, name)
        function.argtypes = [wintypes.HDC]
        function.restype = ctypes.c_int
    return dialog, kernel, gdi


def choose_print_pages(owner, page_count, first_page, last_page):
    if not 1 <= first_page <= last_page <= page_count <= 65535:
        raise ValueError("The guide page range is invalid.")
    dialog, kernel, gdi = _windows_libraries()
    options = PrintDialog()
    options.lStructSize = ctypes.sizeof(options)
    options.hwndOwner = owner
    options.Flags = (
        PD_PAGENUMS | PD_NOSELECTION | PD_RETURNDC
        | PD_USEDEVMODECOPIESANDCOLLATE | PD_HIDEPRINTTOFILE
    )
    options.nMinPage, options.nMaxPage = 1, page_count
    options.nFromPage, options.nToPage = first_page, last_page
    options.nCopies = 1
    selected = False
    try:
        if not dialog.PrintDlgW(ctypes.byref(options)):
            code = dialog.CommDlgExtendedError()
            if code:
                raise OSError(f"Windows could not open the print dialog (error {code:#x}).")
            return None
        first, last = (options.nFromPage, options.nToPage) if options.Flags & PD_PAGENUMS else (1, page_count)
        if not options.hDC or not 1 <= first <= last <= page_count:
            raise ValueError("Windows returned an invalid printer or page range.")
        selected = True
        return PrintSelection(options.hDC, first, last)
    finally:
        if options.hDevMode:
            kernel.GlobalFree(options.hDevMode)
        if options.hDevNames:
            kernel.GlobalFree(options.hDevNames)
        if options.hDC and not selected:
            gdi.DeleteDC(options.hDC)


def release_printer(selection):
    _dialog, _kernel, gdi = _windows_libraries()
    gdi.DeleteDC(selection.dc)


def print_pages(guide_path, selection):
    _dialog, _kernel, gdi = _windows_libraries()
    dc = selection.dc
    started = False
    finished = False
    try:
        width, height, dpi_x, dpi_y = (gdi.GetDeviceCaps(dc, index) for index in (8, 10, 88, 90))
        if min(width, height, dpi_x, dpi_y) <= 0:
            raise OSError("The selected printer did not report a usable page size.")
        info = DocumentInfo(ctypes.sizeof(DocumentInfo), "Mea Tabula user guide", None, None, 0)
        with zipfile.ZipFile(guide_path) as archive:
            if gdi.StartDocW(dc, ctypes.byref(info)) <= 0:
                raise OSError("Windows could not start the print job.")
            started = True
            for number in range(selection.first_page, selection.last_page + 1):
                image_data = archive.read(f"pages/{number:03d}.png")
                with Image.open(io.BytesIO(image_data)) as page:
                    image = page.convert("RGB")
                scale = min(width / dpi_x / image.width, height / dpi_y / image.height)
                printed_width = max(1, round(image.width * scale * dpi_x))
                printed_height = max(1, round(image.height * scale * dpi_y))
                left, top = (width - printed_width) // 2, (height - printed_height) // 2
                if gdi.StartPage(dc) <= 0:
                    raise OSError(f"Windows could not start printing page {number}.")
                ImageWin.Dib(image).draw(dc, (left, top, left + printed_width, top + printed_height))
                if gdi.EndPage(dc) <= 0:
                    raise OSError(f"Windows could not finish printing page {number}.")
            if gdi.EndDoc(dc) <= 0:
                raise OSError("Windows could not finish the print job.")
            finished = True
    finally:
        if started and not finished:
            gdi.AbortDoc(dc)
        gdi.DeleteDC(dc)
