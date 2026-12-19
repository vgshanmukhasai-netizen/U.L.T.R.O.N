use std::env;
use std::fs::File;
use std::io::Read;
use std::process;

fn json_escape(input: &str) -> String {
    let mut out = String::with_capacity(input.len() + 8);
    for ch in input.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out
}

fn fnv1a_64_file(path: &str) -> Result<(String, u64), String> {
    let mut file = File::open(path).map_err(|e| format!("Failed to open '{}': {}", path, e))?;
    let mut hash: u64 = 0xcbf29ce484222325;
    let prime: u64 = 0x100000001b3;
    let mut buf = [0u8; 8192];
    let mut total: u64 = 0;
    loop {
        let n = file.read(&mut buf).map_err(|e| format!("Read error: {}", e))?;
        if n == 0 {
            break;
        }
        total += n as u64;
        for &b in &buf[..n] {
            hash ^= b as u64;
            hash = hash.wrapping_mul(prime);
        }
    }
    Ok((format!("{:016x}", hash), total))
}

fn audit_command(cmd: &str) {
    let low = cmd.to_lowercase();
    let rules: &[(&str, u32, &str)] = &[
        ("rm -rf /", 95, "Destructive root filesystem deletion"),
        ("rm -rf", 80, "Recursive forced deletion"),
        ("del /s /q", 85, "Windows silent recursive delete"),
        ("format ", 95, "Disk format command"),
        ("reg delete", 85, "Windows registry deletion"),
        ("powershell -enc", 90, "Encoded PowerShell execution"),
        ("curl | sh", 92, "Unverified remote script pipe"),
        ("wget | sh", 92, "Unverified remote script pipe"),
        ("shutdown", 70, "System shutdown or reboot trigger"),
        ("taskkill /f", 55, "Forced process termination"),
        ("..", 45, "Potential path traversal sequence"),
        ("mimikatz", 99, "Credential dumping tool reference"),
        ("net user", 60, "Account privilege modification"),
        ("chmod 777", 50, "Overly permissive file mode"),
    ];

    let mut score: u32 = 0;
    let mut findings: Vec<String> = Vec::new();
    for (pattern, weight, desc) in rules {
        if low.contains(pattern) {
            if *weight > score {
                score = *weight;
            }
            findings.push(format!("\"{}\"", json_escape(&format!("{} (matched '{}')", desc, pattern))));
        }
    }

    let verdict = if score >= 80 {
        "BLOCK"
    } else if score >= 45 {
        "REQUIRE_APPROVAL"
    } else {
        "ALLOW"
    };

    println!(
        "{{\"language\":\"rust\",\"execution_mode\":\"native_binary\",\"command\":\"{}\",\"risk_score\":{},\"verdict\":\"{}\",\"findings\":[{}]}}",
        json_escape(cmd),
        score,
        verdict,
        findings.join(",")
    );
}

fn print_health() {
    println!(
        "{{\"language\":\"rust\",\"service\":\"ultron_security\",\"execution_mode\":\"native_binary\",\"memory_safe\":true,\"pid\":{},\"capabilities\":[\"command_audit\",\"fnv1a_integrity_hash\",\"watchdog_health\"]}}",
        process::id()
    );
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 || args[1] == "--health" {
        print_health();
        return;
    }

    match args[1].as_str() {
        "--audit" => {
            let cmd = if args.len() > 2 {
                args[2..].join(" ")
            } else {
                String::new()
            };
            audit_command(&cmd);
        }
        "--hash" => {
            if args.len() < 3 {
                println!("{{\"ok\":false,\"error\":\"Usage: --hash <filepath>\"}}");
                process::exit(1);
            }
            match fnv1a_64_file(&args[2]) {
                Ok((hex, size)) => println!(
                    "{{\"ok\":true,\"language\":\"rust\",\"execution_mode\":\"native_binary\",\"path\":\"{}\",\"bytes\":{},\"fnv1a_64\":\"{}\"}}",
                    json_escape(&args[2]),
                    size,
                    hex
                ),
                Err(err) => {
                    println!("{{\"ok\":false,\"error\":\"{}\"}}", json_escape(&err));
                    process::exit(1);
                }
            }
        }
        _ => print_health(),
    }
}
