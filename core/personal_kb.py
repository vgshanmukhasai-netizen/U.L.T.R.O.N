"""Personal Knowledge Base & RAG Mastery Engine trained specifically for Shanmukh Varanasi (Shannu)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
from threading import RLock
from typing import Any
import uuid

_PUNCT_RE = re.compile(r"[^\w\s+#.-]+")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "can", "could", "do", "does",
    "explain", "for", "from", "give", "how", "i", "in", "is", "it", "me", "my",
    "of", "on", "or", "please", "tell", "that", "the", "this", "to", "what",
    "whats", "when", "where", "which", "who", "why", "will", "with", "would",
    "you", "your", "ultron", "hey", "hi", "about", "define", "mean", "means",
}

_ALIASES = {
    "shannu": "shanmukh",
    "shanmukh": "shanmukh",
    "varanasi": "shanmukh",
    "klu": "klh",
    "kl": "klh",
    "uni": "university",
    "rag": "retrieval augmented generation",
    "oop": "aoop object oriented",
    "aoop": "aoop object oriented",
    "sqli": "sql injection",
    "os": "operating system",
    "db": "database",
    "dbms": "database dbms",
    "ws": "websocket",
    "dsa": "data structures algorithms",
    "ai": "artificial intelligence",
    "ml": "machine learning",
    "llm": "large language model",
    "sec": "security cybersecurity",
}

_TRAIN_PATTERNS = (
    re.compile(
        r"^\s*(?:train(?:\s+ultron)?(?:\s+qa)?|learn\s+qa)\s*[:\-]\s*Q\s*:\s*(.+?)\s*(?:\|\s*A\s*:|=>\s*A\s*:|A\s*:)\s*(.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
    re.compile(
        r"^\s*(?:train(?:\s+ultron)?(?:\s+qa)?|learn\s+qa)\s*[:\-]\s*(.+?)\s*(?:\|\||=>|\|)\s*(.+)$",
        re.IGNORECASE | re.DOTALL,
    ),
)


def normalize_kb_text(text: str) -> str:
    cleaned = _PUNCT_RE.sub(" ", (text or "").strip().lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _tokenize(text: str) -> set[str]:
    norm = normalize_kb_text(text)
    tokens: set[str] = set()
    for raw in norm.split():
        tok = raw.strip(".")
        if not tok or tok in _STOPWORDS:
            continue
        tokens.add(tok)
        if tok in _ALIASES:
            for alias_tok in _ALIASES[tok].split():
                tokens.add(alias_tok)
    return tokens


def _entry(eid: str, cat: str, q: str, a: str, tags: list[str]) -> dict[str, Any]:
    return {
        "id": eid,
        "category": cat,
        "question": q,
        "answer": a,
        "tags": tags,
        "source": "antigravity_personal_training",
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


def _default_entries() -> list[dict[str, Any]]:
    """62 curated probable questions across Shannu's profile, GitHub projects, KLH CSE, AI/Cloud/Sec & ULTRON."""
    return [
        # --- 1. PERSONAL & INTERVIEW (10) ---
        _entry(
            "pers-who", "personal",
            "Who is Shannu / Shanmukh Varanasi?",
            "Shanmukh Varanasi (Shannu) is an AI Systems Architect and B.Tech Computer Science & Engineering student at KL University Hyderabad (KLH, ID 2520030341), creator of U.L.T.R.O.N OS across Windows 11 and iPhone 15, with 33 GitHub repositories and a CyberSecurity internship background.",
            ["who is shannu", "shanmukh varanasi", "about shannu", "who am i", "owner", "operator"],
        ),
        _entry(
            "pers-pitch", "personal",
            "Tell me about yourself / Give me a 30-second elevator pitch for Shanmukh",
            "I'm Shanmukh Varanasi, a Computer Science & Engineering builder at KL University Hyderabad focused on AI systems architecture, full-stack web apps, AWS cloud monitoring, and cybersecurity. My flagship system U.L.T.R.O.N links a Windows 11 Python/FastAPI/React brain with a native SwiftUI iPhone 15 app for real-time voice, vision, AnyDesk screen control, and autonomous coding.",
            ["introduce yourself", "elevator pitch", "tell me about yourself", "bio", "summary"],
        ),
        _entry(
            "pers-qual", "personal",
            "What are Shannu's qualifications and education?",
            "B.Tech in Computer Science & Engineering at KL University Hyderabad (KLH, Roll 2520030341), a completed 4-task CyberSecurity Internship, plus practical project experience in AWS Cloud IoT, Generative AI, Machine Learning, OS Systems Programming (C), Java AOOP, DBMS, and Computer Networks (CNNP).",
            ["qualification", "education", "degree", "college", "klh", "kl university", "credentials"],
        ),
        _entry(
            "pers-github", "personal",
            "What is on Shannu's GitHub profile (vgshanmukhasai-netizen)?",
            "Your GitHub profile `github.com/vgshanmukhasai-netizen` hosts 33 public repositories including U.L.T.R.O.N OS, AWS Smart Cold-Chain Monitor, ESD-IoT (live on Vercel), DBMS Final Hackathon (live on Vercel), App-Demo (live on Vercel), MediSystem, AgriTech DBMS, GHMC Pothole Reporting System, GenAI/ML labs, C OS programming, Java AOOP, CNNP, and CyberSecurity work.",
            ["github", "repositories", "vgshanmukhasai", "repos", "how many repos"],
        ),
        _entry(
            "pers-strengths", "personal",
            "What are Shannu's core technical strengths and stack?",
            "Languages: Python, C, Java, JavaScript, Swift, SQL, HTML/CSS. AI & Cloud: Gemini API, Ollama local LLMs, Whisper/Edge TTS, AWS Cloud/IoT, MongoDB. Frameworks & Systems: FastAPI, React + Vite, SwiftUI, WidgetKit, ReplayKit, WebSockets/P2P LAN, and Web AppSec.",
            ["skills", "tech stack", "strengths", "languages", "what can shannu do"],
        ),
        _entry(
            "pers-hire", "personal",
            "Why should a team hire Shanmukh Varanasi?",
            "Shanmukh builds complete end-to-end production systems rather than isolated scripts: combining systems programming (C, Windows APIs, Swift sockets), modern full-stack/cloud engineering (FastAPI, React, AWS), AI agent orchestration, and security-first testing habits.",
            ["why hire", "why should we hire", "value", "differentiator"],
        ),
        _entry(
            "pers-location", "personal",
            "Where is Shannu based and what is his availability?",
            "Shanmukh is based in Hyderabad, India, studying at KL University Hyderabad, and is currently available for internships, AI/full-stack collaborations, and hackathon builds.",
            ["location", "where", "hyderabad", "availability", "available"],
        ),
        _entry(
            "pers-intern", "personal",
            "What did Shannu do in his CyberSecurity Internship?",
            "He completed a multi-task CyberSecurity Internship (`CyberSecurity-Internship`, Tasks 1–4) plus defensive/offensive payload study (`SQL-Injection-Payloads-List`), focusing on web security vulnerabilities, input sanitization, and hardening portals.",
            ["internship", "cybersecurity internship", "experience", "cyber security"],
        ),
        _entry(
            "pers-goals", "personal",
            "What are Shannu's career goals and interests?",
            "Engineering autonomous AI agent ecosystems, low-latency cross-device operating layers, scalable cloud & IoT architectures, and high-reliability software systems.",
            ["goals", "career", "future", "ambition", "interests"],
        ),
        _entry(
            "pers-portfolio", "personal",
            "How can someone view Shannu's Portfolio inside ULTRON?",
            "Click 'Portfolio' in the left ULTRON sidebar (or say 'open portfolio'). It displays his saailab.org-style profile, KLH qualifications, flagships, systems matrix, searchable 33-repo directory, and supports live GitHub sync.",
            ["portfolio", "resume", "cv", "showcase"],
        ),

        # --- 2. SHANNU'S FLAGSHIP & GITHUB PROJECTS (10) ---
        _entry(
            "proj-ultron", "projects",
            "Explain the U.L.T.R.O.N OS project architecture",
            "U.L.T.R.O.N is a dual-body AI operating layer: (1) Windows 11 host powered by FastAPI, dual Gemini/Ollama LLM brain + Instant Dataset (<10ms warmup), STT/Edge-TTS voice, screen vision copilot, and 20+ automated subsystem modules including Dev Studio & AnyDesk Remote; (2) Native SwiftUI iPhone 15 companion with WidgetKit, Direct LAN/5G failover, Voicemail screening, and ReplayKit whole-screen mirroring.",
            ["ultron project", "explain ultron", "ultron architecture", "flagship"],
        ),
        _entry(
            "proj-aws-cold", "projects",
            "Explain the AWS Cloud Smart Cold-Chain Monitoring project",
            "Your CIS project (`AWS-Cloud-Based-Smart-Cold-Chain-Temperature-Monitoring-and-Alert-System`) models real-time temperature telemetry from cold-chain shipments into AWS cloud services to detect excursions and fire automated threshold alerts before cargo spoils.",
            ["cold chain", "aws project", "temperature monitoring", "cis project"],
        ),
        _entry(
            "proj-esd-iot", "projects",
            "What is the ESD-IOT project?",
            "ESD-IOT (`esd-iot.vercel.app`) is an Embedded System Design & IoT monitoring project combining Python telemetry ingestion with a deployed web dashboard on Vercel for live device state visibility.",
            ["esd", "iot", "esd-iot", "embedded system"],
        ),
        _entry(
            "proj-dbms-hack", "projects",
            "What is the DBMS Final Hackathon project?",
            "`DBMS-final-hackthon` (`dbms-final-hackthon.vercel.app`) is a JavaScript/SQL relational database web platform engineered under hackathon timelines, demonstrating schema normalization, CRUD workflows, and live Vercel deployment.",
            ["dbms hackathon", "final hackathon", "dbms-final-hackthon"],
        ),
        _entry(
            "proj-medisystem", "projects",
            "What is KLH MediSystem?",
            "`KLH_CSE_2025-26_S2_Team-03_MediSystem` is a collaborative Semester 2 CSE team project building a structured healthcare/medical records management system.",
            ["medisystem", "medical system", "healthcare project"],
        ),
        _entry(
            "proj-agritech", "projects",
            "What is the Agriculture AgriTech Farmer Self-Service DBMS app?",
            "`Agriculture-AgriTech-Mobile-App-for-Farmer-Self-Service-DBMS` is a database-driven self-service platform helping farmers manage crop inputs, records, and agricultural services.",
            ["agritech", "agriculture", "farmer app"],
        ),
        _entry(
            "proj-ghmc", "projects",
            "What is the GHMC Pothole Reporting System?",
            "`GHMC-POTHOLE-REPORTING-SYSTEM---DSA` & `ghmc-potholereportingportal` form a Hyderabad civic portal where citizens log in, submit potholes with location, severity, description, and photos, and track municipal repair progress.",
            ["ghmc", "pothole", "civic portal", "hyderabad"],
        ),
        _entry(
            "proj-ossp", "projects",
            "What are the Operating Systems (OSSP) C repositories?",
            "`Operating-System-System-Programming-2520030341-` and `OSSP-2520030341_065_344` implement low-level C system calls, process scheduling, IPC, and OS memory exercises.",
            ["ossp", "system programming", "c project", "operating system lab"],
        ),
        _entry(
            "proj-aoop-lc", "projects",
            "What are the Java AOOP and LeetCode repositories?",
            "`AOOP-Practical_2520030341`, `AOOP-Project-G-10`, `DSA---2`, and `Coding-S3_LeetCode` cover Java object-oriented design patterns, algorithms, and competitive problem solving.",
            ["aoop", "leetcode", "java project", "dsa repo"],
        ),
        _entry(
            "proj-devstudio", "projects",
            "What is ULTRON Dev Studio?",
            "ULTRON Dev Studio turns the Coding tab into a project-folder workspace IDE with file explorer, editor, folder terminal, Gemini/Ollama model switcher, autonomous multi-step builder, and one-click launchers for 13 `ollama launch` CLI/desktop agents.",
            ["dev studio", "coding tab", "ollama launcher", "autonomous builder"],
        ),

        # --- 3. KLH CSE CORE: OS, DBMS, CNNP, JAVA AOOP, DSA (18) ---
        _entry(
            "cse-proc-thread", "cse_core",
            "Difference between a Process and a Thread",
            "A **process** is an independent execution unit with its own isolated virtual address space, PCB, and OS resources (heavy context switch). A **thread** is the smallest schedulable unit inside a process sharing the process's heap, code, and open files while keeping its own stack and registers (fast context switch).",
            ["process vs thread", "process and thread", "multithreading"],
        ),
        _entry(
            "cse-deadlock", "cse_core",
            "What is Deadlock and what are its 4 necessary Coffman conditions?",
            "Deadlock occurs when processes block forever waiting on resources held by each other. All 4 Coffman conditions must hold simultaneously: (1) **Mutual Exclusion**, (2) **Hold and Wait**, (3) **No Preemption**, (4) **Circular Wait**. Break any one condition (e.g., lock ordering breaks Circular Wait) to prevent deadlock.",
            ["deadlock", "coffman conditions", "mutual exclusion", "circular wait"],
        ),
        _entry(
            "cse-paging", "cse_core",
            "Explain Virtual Memory, Paging, and Page Faults",
            "Virtual memory gives each process a large contiguous logical address space backed by RAM + disk. **Paging** splits logical memory into fixed-size **pages** mapped via a **Page Table** (accelerated by TLB) into physical RAM **frames**. Accessing a page not currently in RAM triggers a **Page Fault** interrupt so the OS loads it from disk.",
            ["virtual memory", "paging", "page fault", "tlb", "segmentation"],
        ),
        _entry(
            "cse-sched", "cse_core",
            "Compare CPU Scheduling algorithms (FCFS, SJF, Round Robin, Priority)",
            "**FCFS**: Simple queue, suffers convoy effect. **SJF/SRTF**: Minimizes average waiting time (optimal), risks starvation of long jobs. **Round Robin**: Fixed time quantum gives fair response time for interactive systems. **Priority**: Runs highest-priority tasks first; use **aging** to prevent starvation.",
            ["cpu scheduling", "fcfs", "sjf", "round robin", "starvation"],
        ),
        _entry(
            "cse-mutex-sem", "cse_core",
            "Difference between Mutex and Semaphore",
            "A **Mutex** is a binary locking mechanism with **ownership** — only the thread that locked it can unlock it (used for mutual exclusion). A **Semaphore** is a signaling counter (`wait`/`signal`) without ownership that allows `N` threads concurrently (counting) or coordinates producer-consumer ordering.",
            ["mutex vs semaphore", "mutex", "semaphore", "synchronization"],
        ),
        _entry(
            "cse-acid", "cse_core",
            "Explain ACID properties in DBMS",
            "**Atomicity**: All-or-nothing transaction execution. **Consistency**: Transitions the DB from one valid constraint-preserving state to another. **Isolation**: Concurrent transactions don't corrupt each other's intermediate view. **Durability**: Committed writes survive crashes (via Write-Ahead Logging).",
            ["acid", "dbms acid", "atomicity", "durability", "transaction"],
        ),
        _entry(
            "cse-norm", "cse_core",
            "Explain Database Normalization (1NF, 2NF, 3NF, BCNF)",
            "**1NF**: Atomic column values, no repeating groups. **2NF**: In 1NF + no partial dependency on part of a composite key. **3NF**: In 2NF + no transitive dependencies of non-key columns. **BCNF**: Every determinant `X -> Y` must have `X` as a superkey.",
            ["normalization", "1nf", "2nf", "3nf", "bcnf"],
        ),
        _entry(
            "cse-joins", "cse_core",
            "Explain SQL JOIN types (INNER, LEFT, RIGHT, FULL)",
            "**INNER JOIN**: Only matching rows in both tables. **LEFT JOIN**: All left-table rows + matching right rows (NULL if none). **RIGHT JOIN**: All right-table rows + matching left rows. **FULL OUTER JOIN**: All rows from both tables with NULLs where unmatched.",
            ["sql joins", "inner join", "left join", "outer join", "joins"],
        ),
        _entry(
            "cse-keys", "cse_core",
            "Difference between Super Key, Candidate Key, Primary Key, and Foreign Key",
            "**Super Key**: Any column set uniquely identifying rows. **Candidate Key**: Minimal super key (no redundant column). **Primary Key**: Chosen non-NULL unique candidate key for the table. **Foreign Key**: Column referencing another table's Primary Key for referential integrity.",
            ["primary key", "foreign key", "candidate key", "super key"],
        ),
        _entry(
            "cse-index", "cse_core",
            "How do SQL B-Tree Indexes work and what is the trade-off?",
            "A B+Tree index keeps sorted keys in balanced multi-way nodes with linked leaf pointers, reducing lookups and range scans from `O(N)` table scans to `O(log N)`. Trade-off: faster `SELECT`/`WHERE`/`ORDER BY`, but extra disk/RAM and slightly slower `INSERT`/`UPDATE`/`DELETE` maintenance.",
            ["database index", "b-tree", "indexing", "query optimization"],
        ),
        _entry(
            "cse-osi", "cse_core",
            "List the 7 layers of the OSI Model",
            "7. **Application** (HTTP/DNS/SMTP), 6. **Presentation** (TLS/encoding), 5. **Session** (sessions), 4. **Transport** (TCP/UDP ports), 3. **Network** (IP routing/packets), 2. **Data Link** (MAC/Ethernet frames), 1. **Physical** (bits/cables/RF).",
            ["osi model", "7 layers", "network layers", "cnnp"],
        ),
        _entry(
            "cse-tcp-udp", "cse_core",
            "Difference between TCP and UDP",
            "**TCP** is connection-oriented (3-way SYN/SYN-ACK/ACK handshake), reliable (retransmissions, ordered packets, flow & congestion control) — used for HTTP, SSH, DBs. **UDP** is connectionless with minimal header overhead and no guaranteed delivery — used for live video/screen streaming, DNS, gaming, and ULTRON's LAN discovery beacon.",
            ["tcp vs udp", "tcp", "udp", "three way handshake"],
        ),
        _entry(
            "cse-https", "cse_core",
            "How does HTTPS (TLS) work?",
            "HTTPS wraps HTTP inside TLS: (1) Client & server verify the X.509 certificate, (2) perform asymmetric key exchange (ECDHE) to establish a shared ephemeral session key, (3) encrypt all application traffic symmetrically (AES-GCM/ChaCha20) for confidentiality, integrity, and authenticity.",
            ["https", "tls", "ssl", "http vs https"],
        ),
        _entry(
            "cse-rest-ws", "cse_core",
            "Difference between REST API and WebSockets",
            "**REST** uses stateless HTTP request/response cycles initiated by the client — ideal for CRUD and resources. **WebSockets** upgrade an HTTP connection to a persistent full-duplex TCP channel where server and client push frames both ways in milliseconds — used for ULTRON's `/ws/direct` live telemetry & AnyDesk frames.",
            ["rest vs websocket", "websockets", "rest api", "full duplex"],
        ),
        _entry(
            "cse-oop", "cse_core",
            "What are the 4 Pillars of Object-Oriented Programming (OOP)?",
            "1. **Encapsulation** (bundling state + controlled methods, hiding internals), 2. **Abstraction** (exposing essential behavior via interfaces while hiding complexity), 3. **Inheritance** (reusing/extending parent classes), 4. **Polymorphism** (compile-time overloading & runtime method overriding).",
            ["4 pillars of oop", "oop", "encapsulation", "polymorphism", "inheritance"],
        ),
        _entry(
            "cse-abs-iface", "cse_core",
            "Java Abstract Class vs Interface",
            "An **Abstract Class** models an 'is-a' base with constructors, instance fields, concrete and abstract methods (single inheritance). An **Interface** defines a 'can-do' contract with multiple implementation support, constants, and `default`/`static` methods.",
            ["abstract class vs interface", "java interface", "abstract class"],
        ),
        _entry(
            "cse-solid", "cse_core",
            "Explain SOLID design principles",
            "**S**ingle Responsibility, **O**pen/Closed (open for extension, closed for modification), **L**iskov Substitution (subtypes drop-in safely), **I**nterface Segregation (small focused interfaces), **D**ependency Inversion (depend on abstractions, not concrete classes).",
            ["solid principles", "solid", "design patterns"],
        ),
        _entry(
            "cse-bigo", "cse_core",
            "Common Algorithms & Data Structures Time Complexity (Big-O)",
            "HashMap lookup: `O(1)` avg. Binary Search: `O(log n)`. Heap push/pop: `O(log n)`. MergeSort: `O(n log n)` guaranteed (`O(n)` space). QuickSort: `O(n log n)` avg, `O(n^2)` worst. BFS/DFS: `O(V + E)`. Dijkstra (min-heap): `O((V + E) log V)`.",
            ["big o", "time complexity", "hashmap", "binary search", "quicksort", "mergesort", "dijkstra"],
        ),

        # --- 4. AI / ML / AWS CLOUD / CYBERSECURITY (12) ---
        _entry(
            "ai-rag", "ai_cloud_sec",
            "What is RAG (Retrieval-Augmented Generation)?",
            "**RAG (Retrieval-Augmented Generation)** retrieves relevant verified facts or documents from an external knowledge store at query time and injects them into an LLM's context before generation — drastically reducing hallucinations and keeping answers grounded without retraining weights.",
            ["rag", "retrieval augmented generation", "reduce hallucination"],
        ),
        _entry(
            "ai-transformer", "ai_cloud_sec",
            "How do Transformers and Self-Attention work?",
            "Transformers replace recurrence with parallel **Self-Attention**: each token computes Query (`Q`), Key (`K`), and Value (`V`) vectors (`softmax(QK^T / sqrt(d_k)) V`) across multiple heads, letting every token directly weigh context from all other tokens plus positional encodings.",
            ["transformer", "self attention", "attention mechanism", "llm architecture"],
        ),
        _entry(
            "ai-lora", "ai_cloud_sec",
            "Prompting vs RAG vs Fine-Tuning (LoRA)",
            "**Prompt Engineering** guides style/format quickly. **RAG** supplies fresh private knowledge dynamically with citations. **Fine-Tuning / LoRA** adapts model behavior or domain tone by training small low-rank adapter matrices (`A*B`) instead of updating billions of base weights.",
            ["fine tuning", "lora", "prompting vs rag", "qlora"],
        ),
        _entry(
            "ai-embed", "ai_cloud_sec",
            "What are Embeddings and Vector Databases?",
            "**Embeddings** map text/images into dense numeric vectors where semantic similarity equals geometric closeness (measured via **Cosine Similarity** or dot product). Vector DBs (FAISS, pgvector, Pinecone, MongoDB Atlas Vector) index them with HNSW/IVF for fast approximate nearest-neighbor search.",
            ["embeddings", "vector database", "cosine similarity", "semantic search"],
        ),
        _entry(
            "ai-bias-var", "ai_cloud_sec",
            "Explain Bias-Variance Trade-off, Overfitting, and Underfitting",
            "**Underfitting (High Bias)**: model is too simple and misses patterns on train & test. **Overfitting (High Variance)**: model memorizes noise, scoring high on train but poor on test. Fix overfitting with more data, regularization (L1/L2, Dropout), early stopping, or cross-validation.",
            ["overfitting", "underfitting", "bias variance", "regularization"],
        ),
        _entry(
            "ai-gd", "ai_cloud_sec",
            "How do Gradient Descent and Backpropagation train neural networks?",
            "Forward pass computes predictions and loss `L`. **Backpropagation** applies the chain rule layer-by-layer from output back to inputs to compute gradients `dL/dW`. **Gradient Descent** (SGD/Adam) steps weights opposite the gradient (`W = W - lr * grad`) to minimize loss.",
            ["gradient descent", "backpropagation", "neural network training", "adam"],
        ),
        _entry(
            "cloud-aws", "ai_cloud_sec",
            "Core AWS Cloud Services & When to Use Them",
            "**EC2**: Virtual machines. **Lambda**: Serverless event functions. **S3**: Durable object storage. **RDS/DynamoDB**: Managed SQL / NoSQL. **IAM**: Least-privilege identity & roles. **IoT Core + SNS/SES**: Device telemetry ingestion & real-time alerts (matching Shannu's Cold-Chain project).",
            ["aws", "ec2", "s3", "lambda", "iam", "iot core"],
        ),
        _entry(
            "sec-sqli", "ai_cloud_sec",
            "What is SQL Injection and how do you prevent it?",
            "**SQL Injection (SQLi)** occurs when untrusted user input is concatenated into raw SQL, letting attackers alter query logic (e.g., `' OR '1'='1`). Prevention: always use **parameterized queries / prepared statements**, ORM bindings, strict input validation, and least-privilege DB users.",
            ["sql injection", "sqli", "prevent sqli", "parameterized query"],
        ),
        _entry(
            "sec-xss-csrf", "ai_cloud_sec",
            "Difference between XSS and CSRF",
            "**XSS (Cross-Site Scripting)** injects malicious JS into a trusted site to run inside victims' browsers (defend via context-aware output escaping & CSP). **CSRF (Cross-Site Request Forgery)** tricks a logged-in browser into sending an unwanted authenticated request (defend via `SameSite` cookies & anti-CSRF tokens).",
            ["xss", "csrf", "xss vs csrf", "web security"],
        ),
        _entry(
            "sec-hash-enc", "ai_cloud_sec",
            "Difference between Hashing, Symmetric Encryption, Asymmetric Encryption, and JWT",
            "**Hashing** (SHA-256; salted `bcrypt`/`Argon2` for passwords) is one-way. **Symmetric Encryption** (AES) uses one shared key for fast bulk data. **Asymmetric Encryption** (RSA/ECC) uses public/private keys for key exchange & signatures. **JWT** is a signed token (`header.payload.signature`) for stateless auth.",
            ["hashing vs encryption", "jwt", "aes", "bcrypt", "oauth"],
        ),
        _entry(
            "cloud-cicd", "ai_cloud_sec",
            "What are Docker and CI/CD (GitHub Actions)?",
            "**Docker** packages an app and exact OS libraries into portable containers so it runs identically everywhere. **CI/CD** (like ULTRON's `.github/workflows/build-ios.yml`) automates linting, unit tests, and artifact/IPA builds on every git push.",
            ["docker", "ci cd", "github actions", "containers"],
        ),
        _entry(
            "ai-agents", "ai_cloud_sec",
            "How do AI Agents work (Plan -> Act -> Observe -> Verify)?",
            "Unlike single-turn chatbots, an **AI Agent** runs a tool-calling loop: plans a sub-step, executes real tools (`read_file`, `write_file`, `run_command`, web search), observes actual outputs or errors, self-corrects if a check fails, and stops only after verification passes.",
            ["ai agents", "agentic loop", "react pattern", "tool calling"],
        ),

        # --- 5. ULTRON SUITE SELF-MASTERY (6) ---
        _entry(
            "ult-anydesk", "ultron_mastery",
            "How do I mirror screens between Windows PC and iPhone 15 in ULTRON?",
            "Open **AnyDesk Remote** on Windows and **AnyDesk** inside ULTRON iOS Suite. On **Control PC**, tap/drag/scroll/type/send hotkeys to control your laptop. On **Mirror iPhone**, tap **Mirror ULTRON HUD Only** for app screens or tap the **Whole iPhone Broadcast** ReplayKit icon to stream your entire iPhone screen (Home Screen + all apps) transparently.",
            ["screen mirror", "anydesk", "mirror iphone", "control laptop", "replaykit"],
        ),
        _entry(
            "ult-5g", "ultron_mastery",
            "How do I operate ULTRON when my iPhone is on 5G mobile data and laptop is on Wi-Fi?",
            "Install **Tailscale** on both laptop & iPhone (same account), copy your laptop's `http://100.x.y.z:8765` Tailscale URL into ULTRON Continuity -> Anywhere-on-5G Tunnel and iPhone Settings -> Remote 5G URL, keep `X-ULTRON-Token` set, and `DirectLinkManager` automatically switches from LAN to `5G TUNNEL LIVE`.",
            ["5g", "mobile data", "tailscale", "remote tunnel", "away from wifi"],
        ),
        _entry(
            "ult-ollama", "ultron_mastery",
            "How do I launch Ollama coding agents in ULTRON Dev Studio?",
            "Go to **Dev Studio & Ollama** in the left sidebar, pick or create your project folder, click **Start Ollama** on the right **Ollama Launch Deck**, and click **Launch** beside `dsh`, `omp`, `qwen`, `cline`, `pi`, `droid`, `hermes-desktop`, `hermes`, `openclaw`, `opencode`, `claude`, or `codex` — or say `'ollama launch claude'` in chat.",
            ["ollama launch", "claude code", "codex", "hermes", "qwen", "cline"],
        ),
        _entry(
            "ult-tutor", "ultron_mastery",
            "How can I teach ULTRON new probable questions or rules?",
            "1. Open **Tutor Studio** -> **Personal Q&A Mastery Trainer** to add any question + answer. 2. Or type directly in chat: `train ultron: Q: <question> | A: <verified answer>` or `teach: <rule>`. 3. Use **Test Question** in Tutor Studio to verify instant RAG matching.",
            ["train ultron", "teach ultron", "add question", "tutor studio"],
        ),
        _entry(
            "ult-comms", "ultron_mastery",
            "How do Gmail, Calendar, and iPhone Call Voicemails work in ULTRON?",
            "On boot/resume, ULTRON checks Gmail unread count and Google Calendar events when configured. On iPhone, tapping the volume/power button or saying busy-screening plays your greeting, records caller notes directly into the PC database (`/api/comms/voicemails`), and displays them under Calls & WhatsApp.",
            ["gmail", "calendar", "voicemail", "call screening", "whatsapp"],
        ),
        _entry(
            "ult-tracker", "ultron_mastery",
            "How do Device Tracker and Proximity Auto-Lock work?",
            "Your iPhone pushes live GPS, battery, and LAN IP updates over `/ws/direct` into `DeviceTracker`. You can ring your phone from PC or lock/ping your laptop from iPhone, and Follow-Me Proximity Guard automatically locks your Windows PC if your iPhone moves beyond your configured meter threshold.",
            ["device tracker", "proximity", "find my phone", "ring iphone", "lock pc"],
        ),

        # --- 6. GENERAL ENGINEERING, EXAMS & BEHAVIORAL (6) ---
        _entry(
            "gen-git", "general",
            "Explain essential Git workflow and commands",
            "Check changes: `git status` & `git diff`. Branch safely: `git checkout -b feat/x`. Stage & commit: `git add <files>` -> `git commit -m '...'`. Sync: `git pull --rebase origin main` then `git push origin main`. Inspect history: `git log --oneline`. Never force-push shared `main`.",
            ["git commands", "git workflow", "git rebase", "git branch"],
        ),
        _entry(
            "gen-debug", "general",
            "What is the best systematic approach to debug a failing program?",
            "1. Read the full error/traceback line carefully (file + line number). 2. Reproduce with the smallest failing input. 3. Check recent diffs, environment/paths, and inputs/types at boundaries. 4. Inspect logs or binary-search with assertions. 5. Fix the root cause (not symptoms) and add a regression test.",
            ["debug", "debugging", "fix bug", "troubleshooting"],
        ),
        _entry(
            "gen-sysdesign", "general",
            "How should you answer a System Design interview question?",
            "Follow 5 steps: (1) Clarify functional & scale requirements (DAU, QPS, latency); (2) Define high-level APIs & data model; (3) Sketch core architecture (LB -> services -> DB/cache/queue); (4) Deep-dive bottlenecks (sharding, Redis caching, async queues, CDN); (5) Address monitoring, failures & security.",
            ["system design", "scalability", "high level design"],
        ),
        _entry(
            "gen-study", "general",
            "What is the most effective study technique for CSE exams and coding interviews?",
            "Combine **Active Recall** (close notes and explain concepts/code from memory) + **Spaced Repetition** + **Timed Implementation** (write SQL/C/Java/Python solutions without autocomplete). Use 45–50 minute deep-work blocks with 10-minute breaks instead of passive re-reading.",
            ["study strategy", "exam tips", "prepare for exam", "active recall"],
        ),
        _entry(
            "gen-star", "general",
            "How should you answer behavioral interview questions (STAR method)?",
            "Structure every project or teamwork story with **STAR**: **S**ituation (brief context), **T**ask (your specific responsibility), **A**ction (technical steps, trade-offs & decisions YOU drove), and **R**esult (measurable outcome, latency/accuracy/deployment link or lessons learned).",
            ["star method", "behavioral interview", "hr interview"],
        ),
        _entry(
            "gen-challenge", "general",
            "What was a hard technical challenge Shannu solved (ready interview example)?",
            "While engineering U.L.T.R.O.N's iPhone 15 companion via unsigned CI builds (XcodeGen + Xcode 26), strict concurrency/SDK checks and macOS runner limits initially broke builds, and iOS sandbox limits blocked off-app mirroring. Shannu solved it by writing prebuilt CI binary fallbacks, strict actor-safe Swift modules, Direct LAN->5G WebSocket failover, and a ReplayKit Broadcast Upload Extension backed by automated pytest structural gates.",
            ["biggest challenge", "hardest bug", "difficult problem", "failure overcome"],
        ),

        # --- 7. HUMAN EMOTIONAL INTELLIGENCE & NATURAL CONVERSATION (10) ---
        _entry(
            "hum-exam-stress", "human",
            "I'm stressed about exams / viva tension",
            "Take a deep breath, Shannu — you've built real systems from scratch, so an exam isn't bigger than you. Forget the whole syllabus for 5 minutes: pick just the 2 highest-weight topics, let me quiz you out loud on them one by one, and lock in easy marks first.",
            ["exam stress", "viva tension", "exam anxiety", "nervous about exam"],
        ),
        _entry(
            "hum-burnout", "human",
            "I feel burnt out or stuck coding late at night",
            "Real talk, bro — staring at the same bug at 2 AM multiplies mistakes instead of solving them. Push your current work, drink a glass of water, step away for 10 minutes (or sleep if it's past 1 AM), and let's hit it fresh with clear eyes. I'll keep everything saved right here.",
            ["burnout", "burnt out", "tired of coding", "late night coding"],
        ),
        _entry(
            "hum-win", "human",
            "My project worked / I cracked something huge!",
            "BOOM — that's what I'm talking about, Shannu!! All those late-night builds and debugging rounds just paid off. Celebrate it for a minute, grab something good to eat, and whenever you're ready let's commit it cleanly and show it off on your Portfolio!",
            ["celebrate", "it worked", "project worked", "i did it", "cracked it"],
        ),
        _entry(
            "hum-imposter", "human",
            "I feel like I'm not good enough / imposter syndrome",
            "Stop that thought right there, bro. Look at your actual receipts: 33 GitHub repos, live Vercel apps, an AWS cloud architecture, C OS labs, CyberSecurity internship work, AND a custom Windows+iPhone AI OS. Every strong engineer feels lost right before they level up — you're literally ahead of the curve.",
            ["imposter syndrome", "not good enough", "self doubt", "feeling behind"],
        ),
        _entry(
            "hum-telugu", "human",
            "Enti scene / Em chestunnav ULTRON?",
            "Em ledhu bro, full ready ga kurchunna nee laptop lo! RAM neat ga undi, anni cores online. Nuvvu cheppu — code kottudama, chill avudama, lekapothe edo crazy idea build cheddama?",
            ["enti scene", "em chestunnav", "ela unnav", "telugu"],
        ),
        _entry(
            "hum-decision", "human",
            "Help me make a tough career or project decision",
            "Let's cut through the noise calmly, Shannu: list your 2 options side by side and score them on three things — (1) what teaches you the rarest skill, (2) what ships a real visible proof-of-work fastest, and (3) what keeps your options wide open in 6 months. Tell me the two choices and we'll break them down honestly.",
            ["tough decision", "which should i choose", "confused about career", "decision"],
        ),
        _entry(
            "hum-interview-natural", "human",
            "How do I sound natural and confident in an interview instead of memorized?",
            "Never recite paragraphs word for word. Memorize only 3 anchor bullets per project (Problem, Key Trade-off, Result), pause for 1 second before answering, and explain it like you're walking a friend through your own code — honesty and clarity beat rehearsed buzzwords every time.",
            ["sound natural", "interview confidence", "not memorized", "speaking tips"],
        ),
        _entry(
            "hum-consistency", "human",
            "How do I stay consistent on LeetCode and daily coding habits?",
            "Shrink the daily bar until you can't break it: 1 real problem a day (even 25 minutes) beats a 6-hour Sunday cram. Solve it on paper first, trace edge cases, write down the single pattern takeaway in one line, and review failures 3 days later. Small streaks compound insanely fast.",
            ["stay consistent", "daily habit", "leetcode streak", "discipline"],
        ),
        _entry(
            "hum-bug-calm", "human",
            "I'm frustrated because my code keeps throwing errors",
            "Deep breath, bro — an error message isn't rejecting you, it's literally telling us where to look. Paste the exact traceback here and don't change 5 things at once; we'll isolate the one broken assumption and crush it cleanly.",
            ["frustrated", "keeps throwing errors", "code won't work", "angry at bug"],
        ),
        _entry(
            "hum-late-checkin", "human",
            "Hey, I'm still awake late at night just hanging out",
            "Always here for the quiet night crew, Shannu. No rush, no productivity lectures right now — wanna talk about whatever's on your mind, put on chill music on YouTube Music, or just wind down?",
            ["still awake", "cant sleep", "can't sleep", "night owl", "hanging out"],
        ),
    ]


class PersonalKnowledgeBase:
    """Thread-safe personal Q&A knowledge store powering both LLM RAG injection and offline replies."""

    def __init__(self, storage_path: Path) -> None:
        self._lock = RLock()
        self._storage_path = Path(storage_path)
        self._entries: list[dict[str, Any]] = []
        self._load_or_seed()

    def _load_or_seed(self) -> None:
        defaults = _default_entries()
        with self._lock:
            if not self._storage_path.exists():
                self._entries = defaults
                self._save()
                return
            try:
                raw = json.loads(self._storage_path.read_text(encoding="utf-8"))
                loaded = [item for item in raw if isinstance(item, dict) and item.get("question") and item.get("answer")] if isinstance(raw, list) else []
                existing_ids = {str(item.get("id")) for item in loaded}
                merged = list(loaded)
                added = False
                for d in defaults:
                    if d["id"] not in existing_ids:
                        merged.append(d)
                        added = True
                self._entries = merged if merged else defaults
                if added or not loaded:
                    self._save()
            except Exception:
                self._entries = defaults
                self._save()

    def _save(self) -> None:
        try:
            self._storage_path.parent.mkdir(parents=True, exist_ok=True)
            self._storage_path.write_text(json.dumps(self._entries, indent=2), encoding="utf-8")
        except Exception:
            pass

    @staticmethod
    def parse_train_command(text: str) -> tuple[str, str] | None:
        for pat in _TRAIN_PATTERNS:
            m = pat.match(text or "")
            if m:
                q = m.group(1).strip()
                a = m.group(2).strip()
                if q and a:
                    return q, a
        return None

    def _score_entry(self, query: str, q_tokens: set[str], q_norm: str, entry: dict[str, Any]) -> float:
        eq_norm = normalize_kb_text(entry.get("question", ""))
        tags = [normalize_kb_text(t) for t in (entry.get("tags") or [])]

        if q_norm == eq_norm or q_norm in tags:
            return 1.0

        seq_q = SequenceMatcher(None, q_norm, eq_norm).ratio()
        seq_tag = max((SequenceMatcher(None, q_norm, t).ratio() for t in tags), default=0.0)
        phrase_hit = 0.90 if any((t and len(t) >= 4 and (t in q_norm or q_norm in t)) for t in tags) else 0.0

        doc_tokens = _tokenize(f"{entry.get('question', '')} {' '.join(entry.get('tags') or [])}")
        overlap = 0.0
        if q_tokens and doc_tokens:
            inter = len(q_tokens & doc_tokens)
            if inter > 0:
                precision = inter / len(q_tokens)
                recall = inter / len(doc_tokens)
                overlap = (0.72 * precision) + (0.28 * recall)

        return min(1.0, max(seq_q, seq_tag, phrase_hit, overlap))

    def search(
        self,
        query: str,
        top_k: int = 3,
        category: str | None = None,
    ) -> list[dict[str, Any]]:
        q_norm = normalize_kb_text(query)
        if not q_norm:
            return []
        q_tokens = _tokenize(query)
        scored: list[tuple[float, dict[str, Any]]] = []
        with self._lock:
            for item in self._entries:
                if category and category != "all" and item.get("category") != category:
                    continue
                sc = self._score_entry(query, q_tokens, q_norm, item)
                if sc >= 0.28:
                    scored.append((sc, item))

        scored.sort(key=lambda pair: (-pair[0], pair[1].get("id", "")))
        return [
            {**copy.deepcopy(item), "score": round(sc, 3)}
            for sc, item in scored[: max(1, top_k)]
        ]

    def match_best(self, query: str, min_score: float = 0.62) -> dict[str, Any] | None:
        hits = self.search(query, top_k=1)
        if hits and hits[0]["score"] >= min_score:
            return hits[0]
        return None

    def format_rag_context(self, query: str, top_k: int = 3) -> str:
        hits = [h for h in self.search(query, top_k=top_k) if h["score"] >= 0.40]
        if not hits:
            return ""
        lines = ["Verified Personal & Technical Knowledge Base for Shannu (use when relevant):"]
        for idx, h in enumerate(hits, start=1):
            lines.append(f"{idx}. [{h['category']}] Q: {h['question']}\n   Verified Answer: {h['answer']}")
        return "\n".join(lines)

    def list_entries(self, category: str | None = None, search: str = "") -> list[dict[str, Any]]:
        q = (search or "").strip().lower()
        with self._lock:
            out: list[dict[str, Any]] = []
            for item in self._entries:
                if category and category != "all" and item.get("category") != category:
                    continue
                if q:
                    hay = f"{item.get('question', '')} {item.get('answer', '')} {' '.join(item.get('tags') or [])}".lower()
                    if q not in hay:
                        continue
                out.append(copy.deepcopy(item))
            return out

    def add_entry(
        self,
        question: str,
        answer: str,
        category: str = "custom",
        tags: list[str] | None = None,
        source: str = "shannu",
    ) -> dict[str, Any]:
        clean_q = (question or "").strip()
        clean_a = (answer or "").strip()
        if not clean_q or not clean_a:
            raise ValueError("Both question and answer are required.")
        entry = {
            "id": f"qa-{uuid.uuid4().hex[:8]}",
            "category": (category or "custom").strip().lower(),
            "question": clean_q,
            "answer": clean_a,
            "tags": [str(t).strip().lower() for t in (tags or []) if str(t).strip()] or list(_tokenize(clean_q)),
            "source": source,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        norm_q = normalize_kb_text(clean_q)
        with self._lock:
            for idx, existing in enumerate(self._entries):
                if normalize_kb_text(existing.get("question", "")) == norm_q:
                    entry["id"] = existing["id"]
                    self._entries[idx] = entry
                    self._save()
                    return copy.deepcopy(entry)
            self._entries.insert(0, entry)
            self._save()
            return copy.deepcopy(entry)

    def delete_entry(self, entry_id: str) -> bool:
        with self._lock:
            before = len(self._entries)
            self._entries = [e for e in self._entries if e.get("id") != entry_id]
            if len(self._entries) < before:
                self._save()
                return True
            return False

    def get_summary(self) -> dict[str, Any]:
        with self._lock:
            counts: dict[str, int] = {}
            for item in self._entries:
                cat = str(item.get("category") or "custom")
                counts[cat] = counts.get(cat, 0) + 1
            return {
                "total": len(self._entries),
                "categories": counts,
            }
