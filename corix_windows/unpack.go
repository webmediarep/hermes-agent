// Self-extracting per-user launcher. The payload is built from pinned inputs.
package main

import (
	"archive/zip"
	"bytes"
	"crypto/sha256"
	_ "embed"
	"fmt"
	"io"
	"os"
	"path/filepath"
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

func install(folder string, show func() func()) (string, error) {
	local, err := os.UserCacheDir()
	if err != nil {
		return "", err
	}
	base := filepath.Join(local, folder)
	sum := sha256.Sum256(payload)
	dest := filepath.Join(base, fmt.Sprintf("v-%x", sum[:8]))
	if _, err := os.Stat(filepath.Join(dest, "start.py")); err == nil {
		return dest, nil
	}
	defer show()()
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
