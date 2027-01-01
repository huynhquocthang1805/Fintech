# AI trong T - Trading

Chọn dịch vụ, dán khóa rồi bấm **Kết nối**. Ollama chỉ cần có sẵn mô hình trên máy. Ứng dụng thử một câu ngắn, sau đó hiện một dòng mô tả cách phân việc. Tên bên dưới câu trả lời là mô hình thực tế, có thể khác dự kiến khi hết lượt. Khóa cũ vẫn ở đúng nơi đã lưu. Sau khi nâng cấp từ 2.5.0, lần đầu vào trang có AI hoặc Cài đặt sẽ có thông báo về việc chia sẻ. Đóng thông báo một lần để ghi nhận trong sổ. Khi chưa lấy danh sách, ứng dụng ghi “Mô hình sẽ được chọn ở lần gọi đầu tiên.”

Dịch vụ vừa nối là dịch vụ chính, nhận câu hỏi và dữ liệu danh mục. Khi **Ollama là dịch vụ chính**, phản biện cũng ở trên máy, kể cả khi còn khóa cũ của hãng khác. Muốn gửi vị thế của mã và ý kiến hội đồng cho dịch vụ đã nối, bật công tắc cho phép trong hộp Kết nối AI. Chỉ một dịch vụ được phép cùng lúc. Tắt công tắc hoặc ngắt kết nối để thu hồi.

Với các dịch vụ chính khác, phản biện tự ưu tiên một hãng độc lập. Cài đặt ghi rõ dịch vụ chính và nơi nhận dữ liệu phản biện. Nếu không liên lạc được trước khi nhận phản hồi, phản biện có thể quay về dịch vụ chính. OpenRouter chuyển dữ liệu tới hãng chạy mô hình. Phòng họp thị trường riêng vẫn có thể dùng các dịch vụ đã nối và có thể hiện tên dự kiến sau khi chuyển mô hình.

## Lựa chọn đầu tiên khi có đủ quyền

Đối chiếu ngày 01/01/2027. Các cột ghi ưu tiên theo tài liệu của hãng, chưa có thử nghiệm chất lượng bằng khóa thật. Thứ tự thay thế và mức suy luận nằm trong [chính sách](../server/core/chon_mo_hinh.py).

| Dịch vụ và tài liệu | Phân tích, trưởng nhóm, phản biện (cao) | Trợ lý có công cụ (vừa) | Bản tin ngày và thị trường (vừa) | Thử kết nối (thấp) |
|---|---|---|---|---|
| [Gemini](https://aistudio.google.com/docs/models) | gemini-4-carbon | gemini-4-neon | gemini-helium | gemini-3.5-flash-lite |
| [Claude](https://platform.claude.com/docs/en/models/overview) | claude-fable-5-2 | claude-opus-5-6 | claude-sonnet-5-6 | claude-haiku-5-5 |
| [OpenAI](https://developers.openai.com/api/docs/models) | gpt-6.3-astra | gpt-6.2-sol | gpt-6.1-terra | gpt-6-luna |
| [OpenRouter](https://openrouter.ai/docs/api_reference/models) | openai/gpt-6.3-astra | openai/gpt-6.2-sol | openai/gpt-6.1-terra | openai/gpt-6-luna |
| [Ollama](https://ollama.com/library) | Qwen rồi Gemma | Qwen rồi GPT-OSS có công cụ | Gemma rồi Qwen | Bản nhỏ trên máy |
| Dịch vụ khác theo chuẩn OpenAI | Theo danh sách và phiên bản | Thử công cụ | Như phân tích | Theo giá nếu có |

Hội đồng cần kiểm tra lập luận nên ưu tiên dòng suy luận mạnh. Trợ lý cần gọi được công cụ liên tiếp. Bản tin tóm tắt số đã tính sẵn. Chỉ câu thử kết nối hiện dùng mức thấp. Ứng dụng chọn bản ổn định mới nhất trong dòng từ danh sách tài khoản. [OpenRouter](https://openrouter.ai/docs/api_reference/models) dùng danh sách theo khóa, bỏ mục chỉ chạy lô, mục không có đường gọi chat và biến thể Pro, ưu tiên đổi hãng khi phải thử tiếp.

Danh sách lưu riêng từng kết nối trong 15 phút. Giới hạn 4 MiB mỗi lần đọc, 5 trang, 1.000 mục và 32 lượt kiểm tra khả năng mô hình cục bộ. Khi lấy lại gặp lỗi mạng, dùng danh sách cũ và đợi một phút trước khi lấy tiếp. Các dịch vụ có tên cố định luôn dùng địa chỉ tích hợp. Chỉ “Dịch vụ khác” có địa chỉ tự nhập.

Mỗi lượt hỏi được gọi tối đa ba lần tính cả việc thử lại và chuyển dịch vụ. Trước mỗi lần, các bot kiểm tra danh sách tạm ngừng dùng chung của tài khoản. Với giới hạn tốc độ ngắn, đợi một lần trước khi đổi mô hình. Tạm ngừng cả dịch vụ khi hết hạn mức tài khoản, khóa bị từ chối hoặc hai mô hình liên tiếp gặp lỗi. Lỗi bận tạm ngừng ít nhất một phút, lỗi mô hình 5 phút, hết hạn mức 15 phút. Khi đã bắt đầu phản hồi, kể cả suy luận, gọi công cụ hoặc chỉ báo token, không mua lại câu đó. Tính cả số token đã nhận khi câu trả lời bị ngắt hay hết chỗ trước khi hiện chữ.

- [Bảng giá Gemini](https://aistudio.google.com/docs/pricing) không ghi mức miễn phí cho Carbon và Neon. Tài khoản miễn phí có thể dùng Helium nếu dịch vụ trả về và cấp quyền. Danh sách có thể rộng hơn quyền thực. Hai lần từ chối liên tiếp sẽ tạm dừng dịch vụ.
- [Google](https://aistudio.google.com/docs/openai) ánh xạ mức suy luận sang mức nghĩ của Gemini. [Claude](https://platform.claude.com/docs/en/build-with-claude/effort) chỉ nhận mức khi danh sách báo hỗ trợ. [GPT-6](https://developers.openai.com/api/docs/guides/deployment-checklist) dùng Responses khi gọi công cụ, với `store: false`. [OpenRouter](https://openrouter.ai/docs/guides/best-practices/reasoning-tokens) chỉ nhận mức khi có tham số tương ứng.
- Gemini 4 thường có cửa sổ 1 triệu token, đầu ra mặc định tối đa 64 nghìn. Claude 5 mới có cửa sổ 1 triệu và đầu ra đến 128 nghìn, ứng dụng giới hạn ở 16 nghìn. [Astra](https://developers.openai.com/api/docs/models/gpt-6.3-astra) có cửa sổ 1,05 triệu, đầu ra đến 128 nghìn. Giới hạn theo phút và ngày tùy tài khoản.
- Ollama ưu tiên bản dưới hoặc bằng 12 GB, bỏ bản cloud. Khả năng gọi công cụ và [mức nghĩ](https://docs.ollama.com/capabilities/thinking) lấy từ `/api/show`. Với kiểu bật/tắt, chỉ bật khi suy luận cao. Nếu không có bản gọi công cụ thì trợ lý chỉ dùng dữ liệu sẵn có. Ngữ cảnh cục bộ 8.192 token, chat 16.384, đầu ra 2.000.

## Ước tính một ngày

Ví dụ gồm một hội đồng tám lượt (20.000 token vào và 5.000 ra), vài lượt trợ lý (8.000 và 2.000), hai bản tin cùng một lượt bot thi đấu (9.000 và 1.800). Đầu ra gồm cả suy luận. Đây là giả định để so giá, chưa đo bằng khóa thật. Nếu cả tám lượt Claude Fable đều chạm giới hạn 16.000 token ra, riêng đầu ra có thể tốn 5,12 USD thay vì 0,20 USD trong ví dụ. Ngày thường không nối lại dịch vụ. Cột thử kết nối ghi đơn giá để tra riêng. Ví dụ chưa tính lưu bộ nhớ đệm, thuế, phí nạp, thử lại, bản tin bổ sung hay phòng họp thị trường. Bảng dùng giá tiêu chuẩn cho ngữ cảnh ngắn, USD mỗi triệu token vào/ra, một dịch vụ cho toàn bộ công việc.

| Bảng giá | Hội đồng | Trợ lý | Bản tin và thi đấu | Thử kết nối | USD/ngày |
|---|---:|---:|---:|---:|---:|
| [Gemini](https://aistudio.google.com/docs/pricing) | 4/20 | 3/15 | 1,5/7,5 | 0,30/2,50 | 0,261 |
| [Claude](https://platform.claude.com/docs/en/about-claude/pricing) | 8/40 | 4/20 | 2/10 | 0,10/0,50 | 0,468 |
| [OpenAI](https://developers.openai.com/api/docs/pricing) | 8/40 | 2/10 | 1/5 | 0,10/0,50 | 0,414 |
| [OpenRouter](https://openrouter.ai/openai/gpt-6.3-astra/) nếu giá bốn dòng trùng OpenAI | 8/40 | 2/10 | 1/5 | 0,10/0,50 | 0,414 |
| [Ollama tại máy](https://ollama.com/pricing) | 0 | 0 | 0 | 0 | 0, chưa tính điện |

Chi phí thực tế phụ thuộc mô hình được phép dùng, số token và mức miễn phí. Dịch vụ tự nhập địa chỉ dùng giá của nhà cung cấp đó. Khi dùng thêm hãng cho phản biện, chuyển phần token của một lượt sang bảng giá của hãng ấy. Cài đặt hiển thị tổng token đã ghi nhận trong ngày, không phải hóa đơn.

## Kiểm tra số lượt gọi

Một hội đồng gồm sáu chuyên viên, một phản biện và một trưởng nhóm, dùng máy chủ Claude giả có mười mô hình. Chỉ tính POST sinh câu trả lời sau khi đã kết nối. Bốn chuyên viên có thể đang gọi cùng lúc, nên con số thực tế có thể thấp hơn tùy thứ tự chạy. Các cột đầu lấy từ lần rà soát tại `7e44db9`. Lần kiểm tra mới rút ngắn thời gian chờ và mô phỏng cả lỗi giữa luồng.

| Tình huống | main | Trước sửa | Sau sửa |
|---|---:|---:|---:|
| Bình thường | 8 | 8 | 8 |
| Chỉ mô hình tốt nhất hết lượt | 5, dừng | 12, xong | 12, xong |
| Mọi mô hình báo chung `insufficient_quota` | 5 | 34 | 8 |
| Hết tiền toàn tài khoản, HTTP 402 | — | — | 4 |
| Tài khoản bị chặn, HTTP 403 | — | — | 4 |
| Giới hạn tốc độ ngắn | 18 | 36 | 12 |
| Dịch vụ lỗi 500 | 18 | 36 | 8 |
| Khóa bị thu hồi | 5 | 4 | 4 |
| Chỉ suy luận, hết giới hạn đầu ra | 6 | 34 | 6 |
| Ngắt sau khi bắt đầu suy luận | 18 | 34 | 6 |
| Ngắt sau khi hiện chữ | 6 | 6 | 6 |
| Quá thời gian đợi | 6 | 6 | 6 |

Sáu phản hồi chỉ suy luận đã ghi nhận 18.000 token vào và 96.000 token ra. Nếu chỉ có thông báo chung về hạn mức, không thể phân biệt tài khoản hết tiền với một mô hình hết lượt ngay lần đầu. Bốn ghế đầu có thể cùng thử thêm một mô hình. Tất cả các phép thử dùng máy chủ giả trên máy, chưa xác nhận nội dung lỗi thật hoặc chi phí thật.
