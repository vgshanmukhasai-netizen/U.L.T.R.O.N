package main

import (
	"encoding/json"
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"runtime"
	"strings"
	"sync"
	"time"
)

type HealthReport struct {
	Language      string   `json:"language"`
	Service       string   `json:"service"`
	ExecutionMode string   `json:"execution_mode"`
	GoVersion     string   `json:"go_version"`
	NumCPU        int      `json:"num_cpu"`
	Goroutines    int      `json:"goroutines"`
	LocalIPs      []string `json:"local_ips"`
}

type ProbeResult struct {
	Target    string  `json:"target"`
	Reachable bool    `json:"reachable"`
	RttMs     float64 `json:"rtt_ms"`
	Error     string  `json:"error,omitempty"`
}

func localIPv4s() []string {
	ips := []string{}
	ifaces, err := net.Interfaces()
	if err != nil {
		return ips
	}
	for _, iface := range ifaces {
		if iface.Flags&net.FlagUp == 0 || iface.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, err := iface.Addrs()
		if err != nil {
			continue
		}
		for _, a := range addrs {
			if ipNet, ok := a.(*net.IPNet); ok && ipNet.IP.To4() != nil {
				ips = append(ips, ipNet.IP.String())
			}
		}
	}
	return ips
}

func buildHealth() HealthReport {
	return HealthReport{
		Language:      "go",
		Service:       "ultron_device_hub",
		ExecutionMode: "native_binary",
		GoVersion:     runtime.Version(),
		NumCPU:        runtime.NumCPU(),
		Goroutines:    runtime.NumGoroutine(),
		LocalIPs:      localIPv4s(),
	}
}

func probeTargets(targets []string) []ProbeResult {
	results := make([]ProbeResult, len(targets))
	var wg sync.WaitGroup
	for i, raw := range targets {
		target := strings.TrimSpace(raw)
		if target == "" {
			continue
		}
		wg.Add(1)
		go func(idx int, addr string) {
			defer wg.Done()
			start := time.Now()
			conn, err := net.DialTimeout("tcp", addr, 800*time.Millisecond)
			rtt := float64(time.Since(start).Microseconds()) / 1000.0
			if err != nil {
				results[idx] = ProbeResult{
					Target:    addr,
					Reachable: false,
					RttMs:     rtt,
					Error:     err.Error(),
				}
				return
			}
			_ = conn.Close()
			results[idx] = ProbeResult{
				Target:    addr,
				Reachable: true,
				RttMs:     rtt,
			}
		}(i, target)
	}
	wg.Wait()
	return results
}

func writeJSON(v any) {
	data, _ := json.Marshal(v)
	fmt.Println(string(data))
}

func main() {
	healthFlag := flag.Bool("health", false, "Print Go device hub health report as JSON")
	discoverFlag := flag.Bool("discover", false, "List local non-loopback IPv4 LAN addresses")
	probeFlag := flag.String("probe", "", "Comma-separated host:port list to probe concurrently")
	serveFlag := flag.String("serve", "", "Optional HTTP listen address (e.g. 127.0.0.1:8788)")
	flag.Parse()

	if *serveFlag != "" {
		mux := http.NewServeMux()
		mux.HandleFunc("/health", func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(buildHealth())
		})
		mux.HandleFunc("/discover", func(w http.ResponseWriter, _ *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]any{
				"language":       "go",
				"execution_mode": "native_binary",
				"local_ips":      localIPv4s(),
			})
		})
		if err := http.ListenAndServe(*serveFlag, mux); err != nil {
			fmt.Fprintf(os.Stderr, "server error: %v\n", err)
			os.Exit(1)
		}
		return
	}

	if *probeFlag != "" {
		parts := strings.Split(*probeFlag, ",")
		writeJSON(map[string]any{
			"language":       "go",
			"execution_mode": "native_binary",
			"results":        probeTargets(parts),
		})
		return
	}

	if *discoverFlag {
		writeJSON(map[string]any{
			"language":       "go",
			"execution_mode": "native_binary",
			"local_ips":      localIPv4s(),
		})
		return
	}

	_ = healthFlag
	writeJSON(buildHealth())
}
