# ragbase

**Bộ khung để tự dựng hệ thống RAG của bạn, làm sẵn để đưa thẳng cho agent lập trình của bạn.**

Dùng được với Claude Code, Codex, Antigravity, OpenCode, Cursor, VS Code Copilot và Gemini CLI.

[English](README.md)

RAG nghĩa là: trợ lý tra trong tài liệu *của bạn* trước khi trả lời, và chỉ ra tìm thấy ở đâu. Làm bản demo mất một buổi
chiều. Phần còn lại mới mất hàng tháng: ai được xem gì, file thay đổi liên tục, bảng phải đếm cho đúng, con số không được
bịa, sửa xong biết có tốt lên thật không. Repo này đưa sẵn cho bạn phần còn lại đó:

- **Code chạy được:** khoảng 4.000 dòng Python trên Postgres. Không dùng framework RAG, nên bạn và agent đọc được hết.
- **Bản thiết kế:** lý do của từng quyết định, và khi nào nên chọn khác đi.
- **Kinh nghiệm:** hay hỏng ở đâu, trông như thế nào, sửa ra sao.
- **Các kỹ thuật hay được nhắc tới,** mỗi cái một công tắc: HyDE, multi-query, Corrective RAG, Graph RAG, Multimodal. Nói rõ
  mỗi cái chữa được gì và tốn gì, để bạn chọn theo nhu cầu chứ không theo tên gọi.
- **12 skill:** công thức từng bước để agent làm theo, từ «mới có ý tưởng» tới chạy trên máy chủ cho cả nhóm.

## Bắt đầu cùng agent của bạn

Cần có một trong các agent dưới đây và [Docker](https://docs.docker.com/get-docker/). Biết lập trình thì tốt, không biết cũng làm được.

```bash
git clone https://github.com/Tiendat88/rag-base && cd rag-base
```

| Agent | Mở bằng | Hướng dẫn và skill | Hỏi tài liệu qua |
| --- | --- | --- | --- |
| Claude Code | `claude` | `CLAUDE.md` → `AGENTS.md`, `.claude/skills` | `.mcp.json` |
| Codex | `codex`, rồi đồng ý tin thư mục | `AGENTS.md`, `.agents/skills` | `.codex/config.toml` |
| Antigravity | mở thư mục, hoặc `agy` | `AGENTS.md`, `.agents/skills` | `.agents/mcp_config.json` |
| OpenCode | `opencode` | `AGENTS.md`, `.agents/skills` | `opencode.json` |
| Cursor | mở thư mục | `AGENTS.md`, `.agents/skills` | `.cursor/mcp.json` |
| VS Code Copilot | mở thư mục | `AGENTS.md`, `.agents/skills` | `.vscode/mcp.json` |
| Gemini CLI | `gemini` | `AGENTS.md`, `.agents/skills` | `.gemini/settings.json` |

Mọi thứ có sẵn trong repo, không phải chép gì. Dùng agent khác thì bảo nó đọc `AGENTS.md`.

Rồi nói điều bạn muốn, bằng tiếng Việt:

> Đọc AGENTS.md. Tôi muốn có trợ lý trả lời câu hỏi về ______. Tài liệu nằm ở ______, người dùng là ______. Dùng skill
> design: hỏi tôi những gì cần biết, viết DESIGN.md, rồi dựng bản đầu tiên với một ít file của tôi.

Chỉ muốn xem thử trước:

> Cài đặt với tài liệu mẫu rồi cho tôi xem nó làm được gì.

Sau đó:

> - Câu trả lời này sai: «…». Tìm xem vì sao.
> - Tài liệu của bọn tôi nằm trên Notion, thêm nguồn đó vào.
> - Thư mục Hợp đồng chỉ ban quản lý được xem.
> - Đưa lên máy chủ cho cả nhóm dùng.

## Hoặc tự chạy

```bash
make demo                                            # cài đặt, bật database, nạp tài liệu mẫu, tìm thử một câu
uv run ragbase search "giá thuê xe điện một tuần"
uv run ragbase ask "Tôi được nghỉ phép bao nhiêu ngày?"  # cần đăng nhập Claude, xem dưới
```

Cần [uv](https://docs.astral.sh/uv/) và Docker. Lần đầu tải khoảng 1,7 GB mô hình tìm kiếm. Sau đó mọi thứ trừ phần viết câu
trả lời đều chạy trên máy bạn, không cần khoá.

**Để có câu trả lời**, chọn một trong hai cách:

- **Hỏi ngay trong agent của bạn, không cần khoá API:** mở thư mục này, đồng ý bật máy chủ
  `ragbase`, rồi hỏi «Dùng ragbase: có bao nhiêu đơn sửa đang chờ phụ tùng?» [Dùng từ thư mục khác, Claude Desktop, cả nhóm](.agents/skills/connect/SKILL.md)
- **Dùng `ragbase ask` hoặc API**, phần này trả lời bằng Claude:

```bash
ant auth login   # hoặc đặt ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Repo không có trang web: hỏi ngay trong agent, hoặc gắn giao diện của bạn vào [API](docs/06-api.md).

## Làm được gì

| | |
| --- | --- |
| **Nạp** | Markdown, văn bản, trang web đã lưu, Word, Excel, CSV, PowerPoint, PDF có chữ, lời thoại họp, Google Docs, Sheets, Slides. Tự cập nhật theo thư mục, và tự dừng khi thay đổi trông giống sự cố. |
| **Tìm** | Theo nghĩa và theo từ hiếm, gõ không dấu vẫn ra, rồi xếp hạng lại. Hiểu tiếng Việt và nhiều ngôn ngữ khác. |
| **Phân quyền** | Thư mục → nhóm → người, chặn ngay trong câu truy vấn chứ không dặn trong prompt. Chưa khai quyền thì đóng. |
| **Đếm** | Câu «bao nhiêu» được code đếm qua mọi dòng của bảng. |
| **Dẫn nguồn** | Tới mục, trang, tab hoặc phút. Link do code gắn; con số không có trong tài liệu nào thì bị trả lại. |
| **Che** | Mật khẩu, khoá, số giấy tờ, trước khi lưu và trước khi gửi đi. |
| **Đo** | Tìm đúng tài liệu không, trả lời đúng không, có lộ không. |
| **Kết nối** | MCP cho Claude, Codex, Antigravity, OpenCode, Cursor và các công cụ khác; API JSON. |

## Phần kiến thức

Viết bằng tiếng Anh; nhờ agent «giải thích cho tôi bằng tiếng Việt» là được.

| | |
| --- | --- |
| [RAG nói đơn giản](docs/00-rag-in-plain-words.md) | các khái niệm, và khi nào không cần RAG |
| [Kiến trúc](docs/01-architecture.md) | các phần, quyết định, phương án khác |
| [Nạp](docs/02-loading.md) · [Tìm](docs/03-search.md) · [Trả lời](docs/04-answering.md) | cách làm và lý do từng bước |
| [Quyền và riêng tư](docs/05-permissions-and-privacy.md) | bảo vệ được gì, chưa bảo vệ gì |
| [API](docs/06-api.md) · [Triển khai](docs/07-deploy.md) | giao diện và máy chủ |
| [**Tự thiết kế**](docs/08-design-your-own.md) | từ câu hỏi của bạn ra bản kế hoạch |
| [**Hay hỏng ở đâu**](docs/09-lessons.md) | triệu chứng, nguyên nhân, cách chữa |
| [**Các kỹ thuật RAG**](docs/10-techniques.md) | agentic, modular, HyDE, CRAG, graph, multimodal và các loại khác |

## Tình trạng

Bản 0.1. Đã có test tự động trên Postgres thật: nạp, quyền, che, đếm, vòng trả lời và từng kỹ thuật tuỳ chọn với mô hình giả lập, API và MCP. Đã chạy
thử bằng tay: mô hình tìm kiếm trên máy, container, và hỏi qua MCP từ Claude Code, Codex, Antigravity. OpenCode đã nối được và thấy đủ
skill, chưa thử trọn một câu trả lời. Cấu hình cho Cursor, VS Code, Gemini CLI viết theo tài liệu của họ, chưa mở thử. **Chưa chạy thử với dịch vụ thật:** `ragbase ask`
và các kỹ thuật tuỳ chọn qua Claude API, Voyage và Google Drive. Bạn thử trước thì báo lại giúp.

Chưa có: đăng nhập một lần (SSO), OAuth cho connector trên claude.ai, nhiều nguồn cùng lúc.

[Đóng góp](CONTRIBUTING.md) · [Bảo mật](SECURITY.md) · Giấy phép Apache 2.0. Công ty Lotus Bikes trong tài liệu mẫu là bịa ra.
