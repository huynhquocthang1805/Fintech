# AI trong T - Trading

Chọn dịch vụ, dán khóa rồi bấm **Kết nối**. Ollama chỉ cần có sẵn mô hình trên máy. Ứng dụng thử một câu ngắn, sau đó hiện một dòng mô tả cách phân việc. Tên bên dưới câu trả lời là mô hình thực tế, có thể khác dự kiến khi hết lượt. Khóa cũ vẫn ở đúng nơi đã lưu. Lần đầu sau nâng cấp, dòng mô tả có thể ghi “tự chọn khi gọi” cho tới khi ứng dụng lấy danh sách mới.

Dịch vụ vừa nối là dịch vụ chính. Khi có nhiều kết nối, phản biện ưu tiên dịch vụ còn lại và hãng khác, kể cả khi một đầu là OpenRouter. Khi các lựa chọn đó đều bị giới hạn, phản biện có thể dùng chung hãng. Dữ liệu đưa cho phản biện gồm thông tin mã, vị thế liên quan và ý kiến các bot. Phòng họp thị trường cũng có thể dùng các dịch vụ đã nối. Muốn giữ dữ liệu tại máy, chỉ nối Ollama tại máy và ngắt các dịch vụ còn lại.

## Lựa chọn đầu tiên khi có đủ quyền

Đối chiếu ngày 01/01/2027. Các cột ghi ưu tiên theo tài liệu của hãng, chưa có thử nghiệm chất lượng bằng khóa thật. Thứ tự thay thế và mức suy luận nằm trong [chính sách](../server/core/chon_mo_hinh.py).

| Dịch vụ và tài liệu | Phân tích, trưởng nhóm, phản biện (cao) | Trợ lý có công cụ (vừa) | Bản tin ngày và thị trường (vừa) | Việc ngắn, thử kết nối (thấp) |
|---|---|---|---|---|
| [Gemini](https://aistudio.google.com/docs/models) | gemini-4-carbon | gemini-4-neon | gemini-helium | gemini-3.1-flash-lite |
| [Claude](https://platform.claude.com/docs/en/models/overview) | claude-fable-5-2 | claude-opus-5-6 | claude-sonnet-5-6 | claude-haiku-5-5 |
| [OpenAI](https://developers.openai.com/api/docs/models) | gpt-6.3-astra | gpt-6.2-sol | gpt-6.1-terra | gpt-6-luna |
| [OpenRouter](https://openrouter.ai/docs/api_reference/models) | openai/gpt-6.3-astra | openai/gpt-6.2-sol | openai/gpt-6.1-terra | openai/gpt-6-luna |
| [Ollama](https://ollama.com/library) | Qwen rồi Gemma | Qwen rồi GPT-OSS có công cụ | Gemma rồi Qwen | Bản nhỏ trên máy |
| Dịch vụ khác theo chuẩn OpenAI | Theo danh sách và phiên bản | Thử công cụ | Như phân tích | Theo giá nếu có |

Hội đồng cần kiểm tra lập luận nên ưu tiên dòng suy luận mạnh. Trợ lý cần gọi được công cụ liên tiếp. Bản tin tóm tắt số đã tính sẵn. Việc ngắn ưu tiên chi phí thấp. Ứng dụng chỉ gửi mã do tài khoản trả về, ưu tiên bản ổn định và bản mới trong dòng. Danh sách có thể rộng hơn quyền thực tế. Mỗi kết nối có bộ nhớ riêng trong 15 phút. Khi bị từ chối quyền dùng mô hình, thiếu mô hình hoặc hết hạn mức, ứng dụng thử tiếp trước khi phát chữ đầu tiên, tối đa tám lựa chọn mỗi dịch vụ. Lỗi bận chờ ít nhất một phút, hết hạn mức 15 phút, lỗi mô hình 5 phút. Khóa sai thì dừng thử trên dịch vụ đó.

- [Google](https://aistudio.google.com/docs/openai) ánh xạ mức suy luận sang mức nghĩ của Gemini. [Claude](https://platform.claude.com/docs/en/build-with-claude/effort) chỉ nhận mức khi danh sách báo hỗ trợ. [GPT-6](https://developers.openai.com/api/docs/guides/deployment-checklist) dùng Responses khi gọi công cụ, với `store: false`. [OpenRouter](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) chỉ nhận mức khi có tham số tương ứng.
- Gemini 4 thường có cửa sổ 1 triệu token, đầu ra mặc định tối đa 64 nghìn. Claude 5 mới có cửa sổ 1 triệu và đầu ra đến 128 nghìn, ứng dụng giới hạn ở 16 nghìn. [Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) có cửa sổ 1,05 triệu, đầu ra đến 128 nghìn. Giới hạn theo phút và ngày tùy tài khoản.
- Ollama ưu tiên bản dưới hoặc bằng 12 GB, bỏ bản cloud. Khả năng gọi công cụ và [mức nghĩ](https://docs.ollama.com/capabilities/thinking) lấy từ `/api/show`. Với kiểu bật/tắt, chỉ bật khi suy luận cao. Nếu không có bản gọi công cụ thì trợ lý chỉ dùng dữ liệu sẵn có. Ngữ cảnh cục bộ 8.192 token, chat 16.384, đầu ra 2.000.

## Ước tính một ngày

Ví dụ gồm một hội đồng tám lượt (20.000 token vào và 5.000 ra), vài lượt trợ lý (8.000 và 2.000), hai bản tin cùng một lượt bot thi đấu (9.000 và 1.800). Thêm mười việc ngắn giả định (2.000 và 500). Tính cả token suy luận trong đầu ra. Ví dụ chưa tính lưu bộ nhớ đệm, thuế, phí nạp, thử lại, bản tin bổ sung hay phòng họp thị trường. Bảng dùng giá tiêu chuẩn cho ngữ cảnh ngắn, USD mỗi triệu token vào/ra, một dịch vụ cho toàn bộ công việc.

| Bảng giá | Hội đồng | Trợ lý | Bản tin và thi đấu | Việc ngắn | USD/ngày |
|---|---:|---:|---:|---:|---:|
| [Gemini](https://aistudio.google.com/docs/pricing) | 4/20 | 3/15 | 1,5/7,5 | 0,25/1,50 | 0,2623 |
| [Claude](https://platform.claude.com/docs/en/about-claude/pricing) | 8/40 | 4/20 | 2/10 | 0,10/0,50 | 0,4685 |
| [OpenAI](https://developers.openai.com/api/docs/pricing) | 8/40 | 2/10 | 1/5 | 0,10/0,50 | 0,4145 |
| [OpenRouter](https://openrouter.ai/openai/gpt-6.3-astra/) nếu giá bốn dòng trùng OpenAI | 8/40 | 2/10 | 1/5 | 0,10/0,50 | 0,4145 |
| [Ollama tại máy](https://ollama.com/pricing) | 0 | 0 | 0 | 0 | 0, chưa tính điện |

Chi phí thực tế phụ thuộc mô hình được phép dùng, số token và mức miễn phí. Dịch vụ tự nhập địa chỉ dùng giá của nhà cung cấp đó. Khi dùng thêm hãng cho phản biện, chuyển phần token của một lượt sang bảng giá của hãng ấy. Cài đặt hiển thị tổng token đã ghi nhận trong ngày, không phải hóa đơn.
