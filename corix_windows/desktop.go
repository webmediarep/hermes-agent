// Windows GUI entry point. The desktop runtime has its own profile and never opens a console.
package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"syscall"
	"unsafe"
)

var user32 = syscall.NewLazyDLL("user32.dll")

func wide(text string) *uint16 {
	p, _ := syscall.UTF16PtrFromString(text)
	return p
}

func showInstall() func() {
	ready := make(chan uintptr, 1)
	go func() {
		runtime.LockOSThread()
		defer runtime.UnlockOSThread()
		width, _, _ := user32.NewProc("GetSystemMetrics").Call(0)
		height, _, _ := user32.NewProc("GetSystemMetrics").Call(1)
		hwnd, _, _ := user32.NewProc("CreateWindowExW").Call(0x00040000,
			uintptr(unsafe.Pointer(wide("STATIC"))),
			uintptr(unsafe.Pointer(wide("Hermes  •  Qwen      Подготовка первого запуска…"))),
			0x90800201, (width-460)/2, (height-84)/2, 460, 84, 0, 0, 0, 0)
		ready <- hwnd
		if hwnd == 0 {
			return
		}
		var msg [64]byte
		for {
			ok, _, _ := user32.NewProc("GetMessageW").Call(uintptr(unsafe.Pointer(&msg[0])), 0, 0, 0)
			if int32(ok) <= 0 {
				break
			}
			user32.NewProc("DispatchMessageW").Call(uintptr(unsafe.Pointer(&msg[0])))
			exists, _, _ := user32.NewProc("IsWindow").Call(hwnd)
			if exists == 0 {
				break
			}
		}
	}()
	hwnd := <-ready
	return func() {
		if hwnd != 0 {
			user32.NewProc("PostMessageW").Call(hwnd, 0x10, 0, 0)
		}
	}
}

func run() error {
	root, err := install("HermesQwenChat", showInstall)
	if err != nil {
		return err
	}
	cmd := exec.Command(filepath.Join(root, "window", "Hermes Chat.exe"))
	os.Setenv("PATH", filepath.Join(root, "bin")+";"+os.Getenv("PATH"))
	for _, key := range []string{"ELECTRON_RUN_AS_NODE", "NODE_OPTIONS", "NODE_PATH", "ELECTRON_ENABLE_LOGGING"} {
		os.Unsetenv(key)
	}
	if access != "" {
		os.Setenv("ONYX_API_KEY", access)
	}
	return cmd.Run()
}

func main() {
	if err := run(); err != nil {
		user32.NewProc("MessageBoxW").Call(0, uintptr(unsafe.Pointer(wide(fmt.Sprintf("Не удалось открыть приложение.\n%v", err)))), uintptr(unsafe.Pointer(wide("Hermes • Qwen"))), 0x10)
		os.Exit(1)
	}
}
