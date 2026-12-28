#![forbid(unsafe_code)]

//! Zero-dependency Pure Safe Rust kernel for `verbwire`.
//!
//! Provides deterministic ANSI CSI stripping, FNV-1a 64-bit stream fingerprinting,
//! BPE token estimation, column-zero `@@TOKEN` wire frame validation, and lossless
//! 1-indexed line slicing over a JSON-over-stdio protocol.

/// Strip ANSI CSI terminal escape sequences (`ESC [ ... <final>`).
pub fn strip_ansi(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = String::with_capacity(input.len());
    let mut i = 0usize;
    while i < bytes.len() {
        if bytes[i] == 0x1b && i + 1 < bytes.len() && bytes[i + 1] == b'[' {
            i += 2;
            while i < bytes.len() {
                let b = bytes[i];
                i += 1;
                if (0x40..=0x7e).contains(&b) {
                    break;
                }
            }
            continue;
        }
        if let Some(ch) = input[i..].chars().next() {
            out.push(ch);
            i += ch.len_utf8();
        } else {
            break;
        }
    }
    out
}

/// Deterministic 64-bit FNV-1a hex fingerprint for fast stream identity parity.
pub fn fnv1a_hex(text: &str) -> String {
    let mut hash: u64 = 0xcbf2_9ce4_8422_2325;
    for &b in text.as_bytes() {
        hash ^= u64::from(b);
        hash = hash.wrapping_mul(0x0000_0100_0000_01b3);
    }
    format!("{hash:016x}")
}

/// Estimate BPE token count matching Python `max(1, (len + 3) // 4)` for non-empty text.
pub fn estimate_tokens(text: &str) -> usize {
    if text.is_empty() {
        return 0;
    }
    let chars = text.chars().count();
    let by_chars = chars.div_ceil(4);
    let words = text.split_whitespace().count();
    by_chars.max(words).max(1)
}

/// Validate a single column-zero `@@TOKEN [key=val ...]` wire frame.
pub fn validate_frame_syntax(frame: &str) -> (bool, String) {
    if !frame.starts_with("@@") {
        return (false, "MISSING_SENTINEL".to_string());
    }
    for b in frame.bytes() {
        if b < 0x20 || b == 0x7f {
            return (false, "CONTROL_BYTE_FORBIDDEN".to_string());
        }
    }
    let body = &frame[2..];
    let mut parts = body.split_whitespace();
    let token = match parts.next() {
        Some(t) if !t.is_empty() => t,
        _ => return (false, "EMPTY_TOKEN".to_string()),
    };
    let mut chars = token.chars();
    let first_ok = matches!(chars.next(), Some('A'..='Z'));
    if !first_ok || !token.chars().all(|c| matches!(c, 'A'..='Z' | '0'..='9' | '_')) {
        return (false, "INVALID_TOKEN_SYNTAX".to_string());
    }
    for kv in parts {
        let Some((k, v)) = kv.split_once('=') else {
            return (false, "MALFORMED_SLOT".to_string());
        };
        if k.is_empty()
            || v.is_empty()
            || !k.chars().all(|c| matches!(c, 'a'..='z' | '0'..='9' | '_'))
        {
            return (false, "INVALID_SLOT_KEY_OR_VALUE".to_string());
        }
    }
    (true, token.to_string())
}

/// Lossless 1-indexed line slicing matching Python `slice_lines_py`.
pub fn slice_lines(raw: &str, start: usize, end: usize) -> (usize, usize, usize, String) {
    let lines: Vec<&str> = raw.lines().collect();
    let total = lines.len();
    if total == 0 {
        return (1, 0, 0, String::new());
    }
    let s = start.max(1);
    let e = end.min(total).max(s).min(total);
    if s > total {
        return (s, e, total, String::new());
    }
    let joined = lines[(s - 1)..e].join("\n");
    (s, e, total, joined)
}

fn escape_json_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn extract_json_string(raw: &str, key: &str) -> Option<String> {
    let needle = format!("\"{key}\"");
    let pos = raw.find(&needle)?;
    let rest = &raw[pos + needle.len()..];
    let colon = rest.find(':')?;
    let after_colon = rest[colon + 1..].trim_start();
    if !after_colon.starts_with('"') {
        return None;
    }
    let mut out = String::new();
    let mut chars = after_colon[1..].chars();
    while let Some(ch) = chars.next() {
        match ch {
            '"' => return Some(out),
            '\\' => match chars.next()? {
                '"' => out.push('"'),
                '\\' => out.push('\\'),
                'n' => out.push('\n'),
                'r' => out.push('\r'),
                't' => out.push('\t'),
                'u' => {
                    let mut hex = String::with_capacity(4);
                    for _ in 0..4 {
                        hex.push(chars.next()?);
                    }
                    if let Ok(code) = u32::from_str_radix(&hex, 16) {
                        if let Some(decoded) = char::from_u32(code) {
                            out.push(decoded);
                        }
                    }
                }
                other => out.push(other),
            },
            other => out.push(other),
        }
    }
    None
}

fn extract_json_usize(raw: &str, key: &str) -> Option<usize> {
    let needle = format!("\"{key}\"");
    let pos = raw.find(&needle)?;
    let rest = &raw[pos + needle.len()..];
    let colon = rest.find(':')?;
    let after_colon = rest[colon + 1..].trim_start();
    let digits: String = after_colon.chars().take_while(|c| c.is_ascii_digit()).collect();
    digits.parse::<usize>().ok()
}

/// Dispatch one JSON request line and return one JSON response line.
pub fn handle_json_line(raw: &str) -> String {
    let op = extract_json_string(raw, "op").unwrap_or_default();
    match op.as_str() {
        "ping" => {
            "{\"ok\":true,\"worker\":\"verbwire-worker\",\"version\":\"0.1.0\",\"unsafe\":false}"
                .to_string()
        }
        "strip_ansi_and_index" => {
            let text = extract_json_string(raw, "text").unwrap_or_default();
            let cleaned = strip_ansi(&text);
            let lines = cleaned.lines().count();
            let chars = cleaned.chars().count();
            let tokens = estimate_tokens(&cleaned);
            let fp = fnv1a_hex(&cleaned);
            format!(
                "{{\"ok\":true,\"cleaned\":{},\"lines\":{},\"chars\":{},\"tokens_est\":{},\"fnv1a\":\"{}\"}}",
                escape_json_str(&cleaned),
                lines,
                chars,
                tokens,
                fp
            )
        }
        "validate_frame" => {
            let frame = extract_json_string(raw, "frame").unwrap_or_default();
            let (valid, detail) = validate_frame_syntax(&frame);
            format!(
                "{{\"ok\":true,\"valid\":{},\"detail\":{}}}",
                valid,
                escape_json_str(&detail)
            )
        }
        "slice_lines" => {
            let text = extract_json_string(raw, "text").unwrap_or_default();
            let start = extract_json_usize(raw, "start").unwrap_or(1);
            let end = extract_json_usize(raw, "end").unwrap_or(40);
            let (s, e, total, content) = slice_lines(&text, start, end);
            format!(
                "{{\"ok\":true,\"start\":{},\"end\":{},\"total_lines\":{},\"content\":{}}}",
                s,
                e,
                total,
                escape_json_str(&content)
            )
        }
        _ => "{\"ok\":false,\"error\":\"UNKNOWN_OP\"}".to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_strip_ansi_and_tokens() {
        let cleaned = strip_ansi("\x1b[31mFAIL\x1b[0m line 1\n\x1b[32mPASS\x1b[0m line 2");
        assert_eq!(cleaned, "FAIL line 1\nPASS line 2");
        assert!(estimate_tokens(&cleaned) >= 4);
        assert_eq!(fnv1a_hex(&cleaned).len(), 16);
    }

    #[test]
    fn test_validate_frame_syntax() {
        assert_eq!(validate_frame_syntax("@@PASS target=tests/ count=12"), (true, "PASS".to_string()));
        assert!(!validate_frame_syntax("PASS target=tests/").0);
        assert!(!validate_frame_syntax("@@PASS bad\nline").0);
        assert!(!validate_frame_syntax("@@pass target=x").0);
    }

    #[test]
    fn test_slice_lines_and_json_dispatch() {
        let (s, e, total, content) = slice_lines("a\nb\nc\nd", 2, 3);
        assert_eq!((s, e, total, content), (2, 3, 4, "b\nc".to_string()));
        let pong = handle_json_line("{\"op\":\"ping\"}");
        assert!(pong.contains("\"verbwire-worker\""));
    }
}
