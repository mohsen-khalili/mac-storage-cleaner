"""Asks macOS to delete one item from the Photos library: python3 -m mac_storage_cleaner.photokit ID

macOS shows the item and asks the person first. What they delete goes to Recently Deleted, and with iCloud Photos also
from their other devices. This runs as a process of its own, because macOS stops a program at once if the app it was
started from may not ask for photos, and that must not take the whole app down.
"""
import ctypes
import sys
import threading

READ_AND_WRITE = 2
NOT_ASKED, ALLOWED, SOME_ALLOWED = 0, 3, 4  # PHAuthorizationStatus
CANCELLED = 3072  # PHPhotosErrorUserCancelled
DELETED, MISSING, REFUSED, STOPPED, FAILED = "deleted", "missing", "refused", "stopped", "failed"
P = ctypes.c_void_p


class Descriptor(ctypes.Structure):
    _fields_ = [("reserved", ctypes.c_ulong), ("size", ctypes.c_ulong)]


class Block(ctypes.Structure):
    """What Apple's frameworks expect where they take a piece of code to run."""
    _fields_ = [("isa", P), ("flags", ctypes.c_int), ("reserved", ctypes.c_int), ("invoke", P), ("descriptor", ctypes.POINTER(Descriptor))]


class Mac:
    def __init__(self):
        self.objc = ctypes.CDLL("/usr/lib/libobjc.A.dylib")
        self.objc.objc_getClass.restype = self.objc.sel_registerName.restype = P
        self.objc.objc_getClass.argtypes = self.objc.sel_registerName.argtypes = [ctypes.c_char_p]
        self.system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        ctypes.CDLL("/System/Library/Frameworks/Foundation.framework/Foundation")
        ctypes.CDLL("/System/Library/Frameworks/Photos.framework/Photos")
        self.kept = []  # blocks must outlive the call that got them

    def cls(self, name):
        return self.objc.objc_getClass(name.encode())

    def send(self, target, selector, *args, types=(), returns=P):
        call = ctypes.CFUNCTYPE(returns, P, P, *types)(("objc_msgSend", self.objc))
        return call(target, self.objc.sel_registerName(selector.encode()), *args)

    def text(self, words):
        return self.send(self.cls("NSString"), "stringWithUTF8String:", words.encode(), types=[ctypes.c_char_p])

    def block(self, code, *types):
        invoke = ctypes.CFUNCTYPE(None, P, *types)(lambda _, *args: code(*args))
        about = Descriptor(0, ctypes.sizeof(Block))
        isa = ctypes.addressof(P.in_dll(self.system, "_NSConcreteGlobalBlock"))
        block = Block(isa, 1 << 28, 0, ctypes.cast(invoke, P), ctypes.pointer(about))
        self.kept.append((invoke, about, block))
        return ctypes.addressof(block)


def allowed(mac):
    library = mac.cls("PHPhotoLibrary")

    def status():
        return mac.send(library, "authorizationStatusForAccessLevel:", READ_AND_WRITE, types=[ctypes.c_long], returns=ctypes.c_long)
    if status() == NOT_ASKED:
        answered = threading.Event()
        mac.send(library, "requestAuthorizationForAccessLevel:handler:", READ_AND_WRITE, mac.block(lambda _: answered.set(), ctypes.c_long),
                 types=[ctypes.c_long, P], returns=None)
        answered.wait()
    return status() in (ALLOWED, SOME_ALLOWED)


def delete(uuid):
    mac = Mac()
    mac.send(mac.send(mac.cls("NSAutoreleasePool"), "alloc"), "init")  # lives as long as this process
    if not allowed(mac):
        return REFUSED
    ids = mac.send(mac.cls("NSArray"), "arrayWithObject:", mac.text(uuid + "/L0/001"), types=[P])
    found = mac.send(mac.cls("PHAsset"), "fetchAssetsWithLocalIdentifiers:options:", ids, None, types=[P, P])
    if mac.send(found, "count", returns=ctypes.c_ulong) != 1:
        return MISSING
    change = mac.block(lambda: mac.send(mac.cls("PHAssetChangeRequest"), "deleteAssets:", found, types=[P], returns=None))
    error = P()
    library = mac.send(mac.cls("PHPhotoLibrary"), "sharedPhotoLibrary")
    if mac.send(library, "performChangesAndWait:error:", change, ctypes.byref(error), types=[P, P], returns=ctypes.c_bool):
        return DELETED
    return STOPPED if error and mac.send(error, "code", returns=ctypes.c_long) == CANCELLED else FAILED


def main(args):
    print(delete(args[-1]))


if __name__ == "__main__":
    main(sys.argv)
