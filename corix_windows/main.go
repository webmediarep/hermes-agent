package main

import (
	"bufio"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

func run() error {
	root, err := install("HermesQwen", func() func() {
		fmt.Fprintln(os.Stderr, "Hermes Agent • Qwen   Распаковка компонентов при первом запуске…")
		return func() {}
	})
	if err != nil {
		return err
	}
	args := append([]string{"-I", "-X", "utf8", filepath.Join(root, "start.py")}, os.Args[1:]...)
	cmd := exec.Command(filepath.Join(root, "python", "python.exe"), args...)
	cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
	os.Setenv("PATH", filepath.Join(root, "bin")+";"+os.Getenv("PATH"))
	if access != "" {
		if err := os.Setenv("ONYX_API_KEY", access); err != nil {
			return err
		}
	}
	return cmd.Run()
}

func main() {
	kernel := syscall.NewLazyDLL("kernel32.dll")
	kernel.NewProc("SetConsoleOutputCP").Call(65001)
	kernel.NewProc("SetConsoleCP").Call(65001)
	if err := run(); err != nil {
		if _, ok := err.(*exec.ExitError); !ok {
			fmt.Fprintln(os.Stderr, err)
		}
		if len(os.Args) == 1 {
			fmt.Fprintln(os.Stderr, "Нажмите Enter, чтобы закрыть окно.")
			bufio.NewReader(os.Stdin).ReadString('\n')
		}
		os.Exit(1)
	}
}
