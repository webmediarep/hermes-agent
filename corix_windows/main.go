// Self-extracting per-user launcher. The payload is built from pinned inputs.
package main

import (
	"archive/zip"
	"bufio"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"syscall"
)

//go:embed payload.zip
var payload []byte

//go:embed access.txt
var access string

func unpack(root string) error {
	z, err := zip.NewReader(bytes.NewReader(payload), int64(len(payload)))
	if err != nil {
		return err
	}
	for _, member := range z.File {
		rel, err := filepath.Localize(member.Name)
		if err != nil || !filepath.IsLocal(rel) {
			return fmt.Errorf("invalid path %q", member.Name)
		}
		path := filepath.Join(root, rel)
		if err = os.MkdirAll(filepath.Dir(path), 0700); err != nil {
			return err
		}
		input, err := member.Open()
		if err != nil {
			return err
		}
		out, err := os.OpenFile(path, os.O_CREATE|os.O_EXCL|os.O_WRONLY, 0600)
		if err != nil {
			input.Close()
			return err
		}
		_, err = io.Copy(out, input)
		input.Close()
		closeErr := out.Close()
		if err != nil {
			return err
		}
		if closeErr != nil {
			return closeErr
		}
	}
	return nil
}

func install() (string, error) {
	local, err := os.UserCacheDir()
	if err != nil {
		return "", err
	}
	base := filepath.Join(local, "HermesQwen")
	sum := sha256.Sum256(payload)
	dest := filepath.Join(base, fmt.Sprintf("v-%x", sum[:8]))
	if _, err := os.Stat(filepath.Join(dest, "start.py")); err == nil {
		return dest, nil
	}
	fmt.Fprintln(os.Stderr, "Hermes Agent • Qwen   Распаковка компонентов при первом запуске…")
	if err := os.MkdirAll(base, 0700); err != nil {
		return "", err
	}
	stage, err := os.MkdirTemp(base, "stage-")
	if err != nil {
		return "", err
	}
	defer os.RemoveAll(stage)
	if err = unpack(stage); err != nil {
		return "", err
	}
	if err = os.Rename(stage, dest); err != nil {
		if _, check := os.Stat(filepath.Join(dest, "start.py")); check != nil {
			return "", err
		}
	}
	return dest, nil
}

func run() error {
	root, err := install()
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
