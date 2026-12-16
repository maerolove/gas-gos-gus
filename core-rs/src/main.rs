// core: ядро GAS (Tier-0 классификатор) на Rust под wasm32-wasip1.
// Тот же алгоритм, что в Python `gnu/classifier.py`: n-граммы (слова, биграммы,
// char-3), CRC32 (zlib) % 2^18, softmax-SGD (lr 0.35, 10 эпох).
use std::io::{Read, Write};

const DIM: usize = 1 << 18;
const LR: f32 = 0.35;

fn crc32(data: &[u8]) -> u32 {
    let mut crc: u32 = 0xFFFF_FFFF;
    for &b in data {
        crc ^= b as u32;
        for _ in 0..8 {
            let mask = (crc & 1).wrapping_neg();
            crc = (crc >> 1) ^ (0xEDB8_8320 & mask);
        }
    }
    !crc
}

fn bucket(tok: &str) -> usize {
    (crc32(tok.as_bytes()) as usize) % DIM
}

fn tokens(text: &str) -> Vec<String> {
    let t = text.to_lowercase().replace('ё', "е");
    let mut words: Vec<String> = Vec::new();
    let mut cur = String::new();
    for ch in t.chars() {
        if ch.is_alphanumeric() || ch == '_' {
            cur.push(ch);
        } else if !cur.is_empty() {
            words.push(std::mem::take(&mut cur));
        }
    }
    if !cur.is_empty() {
        words.push(cur);
    }

    let mut feats: Vec<String> = words.clone();
    for i in 0..words.len().saturating_sub(1) {
        feats.push(format!("{}_{}", words[i], words[i + 1]));
    }
    for w in &words {
        let w2: Vec<char> = format!("<{}>", w).chars().collect();
        if w2.len() >= 3 {
            for i in 0..=(w2.len() - 3) {
                feats.push(w2[i..i + 3].iter().collect::<String>());
            }
        }
    }
    feats
}

struct Model {
    labels: Vec<String>,
    cap: usize,
    w: Vec<f32>,
}

impl Model {
    fn new(cap: usize) -> Self {
        Model { labels: Vec::new(), cap, w: vec![0.0; DIM * cap] }
    }

    fn ensure(&mut self, label: &str) -> usize {
        if let Some(i) = self.labels.iter().position(|x| x == label) {
            return i;
        }
        self.labels.push(label.to_string());
        self.labels.len() - 1
    }

    fn scores(&self, feats: &[String]) -> Vec<f64> {
        let l = self.labels.len();
        let mut s = vec![0.0f64; l];
        for f in feats {
            let base = bucket(f) * self.cap;
            for c in 0..l {
                s[c] += self.w[base + c] as f64;
            }
        }
        s
    }

    fn softmax(z: &[f64]) -> Vec<f64> {
        let mx = z.iter().cloned().fold(f64::NEG_INFINITY, f64::max);
        let mut out: Vec<f64> = z.iter().map(|v| (v - mx).exp()).collect();
        let sum: f64 = out.iter().sum::<f64>() + 1e-9;
        for v in out.iter_mut() {
            *v /= sum;
        }
        out
    }

    fn fit(&mut self, text: &str, label: &str) {
        let feats = tokens(text);
        if feats.is_empty() {
            return;
        }
        let ci = self.ensure(label);
        let l = self.labels.len();
        let p = Self::softmax(&self.scores(&feats));
        for f in &feats {
            let base = bucket(f) * self.cap;
            for c in 0..l {
                let mut grad = p[c] as f32;
                if c == ci {
                    grad -= 1.0;
                }
                self.w[base + c] -= LR * grad;
            }
        }
    }

    fn predict(&self, text: &str) -> (usize, f64, Vec<f64>) {
        let p = Self::softmax(&self.scores(&tokens(text)));
        let mut best = 0usize;
        for i in 0..p.len() {
            if p[i] > p[best] {
                best = i;
            }
        }
        let mut second: Option<usize> = None;
        for i in 0..p.len() {
            if i == best {
                continue;
            }
            second = Some(match second {
                Some(s) if p[s] >= p[i] => s,
                _ => i,
            });
        }
        let sec = second.unwrap_or(best);
        (best, p[best] - p[sec], p)
    }
}

fn seed() -> Vec<(&'static str, Vec<&'static str>)> {
    vec![
        ("devops", vec!["kubectl под падает", "деплой не проходит", "контейнер не стартует", "docker compose упал", "ci пайплайн красный", "nginx 502 ошибка"]),
        ("network", vec!["днс не резолвится", "сеть не работает", "не пингуется хост", "vpn не подключается", "таймаут соединения", "порт закрыт фаерволом"]),
        ("code", vec!["напиши функцию на python", "исправь баг в коде", "отрефактори модуль", "добавь тест", "почему падает скрипт", "сделай сортировку"]),
        ("system", vec!["диск заполнен", "память кончается", "процесс жрет cpu", "система тормозит", "очередь задач встала", "лог растет"]),
        ("reasoning", vec!["почему это работает", "объясни логику", "сравни два подхода", "какой вариант лучше", "докажи утверждение", "разбери ошибку в рассуждении"]),
        ("security", vec!["подозрительный логин", "утечка токена", "нужна ротация ключей", "ктото получил доступ", "аудит прав", "закрыть уязвимость"]),
    ]
}

fn main() {
    let groups = seed();
    let mut model = Model::new(groups.len());
    for _ in 0..10 {
        for (label, texts) in &groups {
            for t in texts {
                model.fit(t, label);
            }
        }
    }
    let labels = model.labels.clone();

    // Вход: первый аргумент командной строки или stdin (WASI: аргументы/поток).
    let args: Vec<String> = std::env::args().collect();
    if args.len() > 2 && args[1] == "--tokens" {
        let f = tokens(&args[2]);
        println!("{}", f.join("|"));
        return;
    }
    if args.len() > 2 && args[1] == "--bucket" {
        println!("{}", bucket(&args[2]));
        return;
    }
    let text = if args.len() > 1 {
        args[1..].join(" ")
    } else {
        let mut buf = String::new();
        let _ = std::io::stdin().read_to_string(&mut buf);
        buf
    };
    let text = text.trim();
    if text.is_empty() {
        eprintln!("usage: core <text>  or pipe text to stdin");
        std::process::exit(2);
    }

    let (best, margin, probs) = model.predict(text);
    let mut probs_json = String::new();
    for (i, p) in probs.iter().enumerate() {
        if i > 0 {
            probs_json.push(',');
        }
        probs_json.push_str(&format!("\"{}\":{:.4}", labels[i], p));
    }
    let out = format!(
        "{{\"label\":\"{}\",\"margin\":{:.4},\"probs\":{{{}}}}}\n",
        labels[best], margin, probs_json
    );
    let _ = std::io::stdout().write_all(out.as_bytes());
}
