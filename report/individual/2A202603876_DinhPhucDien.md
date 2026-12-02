# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Đinh Phúc Diên
- MSSV: 2A202603876
- Link repo và commit code đã chạy: https://github.com/dinhphucdien179/K5-L3B-Track3-Day18-DinhPhucDien-2A202603876-MemorySystems4Agent
- Python, hệ điều hành, lệnh cài đặt và chạy: Python 3.12.13 trong môi trường Conda `AI20k`, Ubuntu 24.04.5 LTS. Từ thư mục gốc của repository, chạy các lệnh sau.

```bash
export LAB_FORCE_OFFLINE=1
conda run -n AI20k python -m pip install -r lab/config/requirements.txt
conda run -n AI20k python lab/tools/check_frozen.py
conda run -n AI20k python lab/tools/test_lab.py -q
conda run -n AI20k python lab/src/benchmark.py
```

Để đối chiếu phiên bản đã đo, lệnh `sha256sum lab/src/*.py lab/tests/student/test_agents.py | sha256sum` cho kết quả `a2a4dd8d1345ce770a69d6171080af6c4e079ce7e704c1a6a201f7e168de4144`.

## Thiết kế CP1–CP3

Baseline lưu tin nhắn trong RAM, phân biệt các phiên theo cặp `user_id` và `thread_id`. Khi trả lời, agent chỉ đọc lịch sử của phiên hiện tại. Advanced dùng cùng cách tách phiên và lưu thêm hồ sơ Markdown cho từng người dùng tại `profiles/<user_id>/User.md`. Mỗi thuộc tính chiếm một dòng trong hồ sơ. Hàm `path_for` kiểm tra mã người dùng và đường dẫn tệp để thao tác đọc, ghi nằm trong thư mục hồ sơ. [BaselineAgent](../../lab/src/agent_baseline.py) · [UserProfileStore](../../lab/src/memory_store.py)

Hàm `extract_profile_updates` tách lời khai theo từng vế và bỏ qua câu hỏi. Khi người dùng đính chính nơi ở, Advanced thay giá trị cũ trong hồ sơ. Một địa danh xuất hiện trong câu hỏi hoặc lời kể về chuyến công tác không đủ căn cứ để cập nhật nơi ở. Khi tạo lại agent từ cùng thư mục dữ liệu, Advanced đọc được hồ sơ đã lưu. [AdvancedAgent](../../lab/src/agent_advanced.py)

Cả hai agent dùng hàm `estimate_tokens`: bỏ khoảng trắng ở hai đầu, lấy số ký tự chia bốn rồi làm tròn lên. Với Advanced, `CompactMemoryManager` theo dõi riêng từng thread. Khi tổng số token của bản tóm tắt và các tin nhắn vượt ngưỡng 600, bộ quản lý giữ nguyên bốn tin gần nhất và gộp phần cũ vào bản tóm tắt trước đó. Cách gộp này giữ lại các thuộc tính đã nhận diện qua nhiều lần nén. [estimate_tokens và CompactMemoryManager](../../lab/src/memory_store.py)

## Hai bảng benchmark CP4

**Standard**

| Agent    |   Agent tokens only |   Prompt tokens processed |   Cross-session recall |   Response quality |   Memory growth (bytes) |   Compactions |
|----------|---------------------|---------------------------|------------------------|--------------------|-------------------------|---------------|
| Baseline |                2328 |                     10833 |                  0.000 |              0.000 |                       0 |             0 |
| Advanced |                2498 |                     19611 |                  1.000 |              5.000 |                     459 |             0 |

**Long-Context Stress**

| Agent    |   Agent tokens only |   Prompt tokens processed |   Cross-session recall |   Response quality |   Memory growth (bytes) |   Compactions |
|----------|---------------------|---------------------------|------------------------|--------------------|-------------------------|---------------|
| Baseline |                2542 |                     21201 |                  0.000 |              0.000 |                       0 |             0 |
| Advanced |                2621 |                      8981 |                  1.000 |              5.000 |                     374 |            11 |

Hai lần chạy trên dữ liệu trạng thái mới cho kết quả giống nhau từng byte. [Log benchmark](../../lab/results/benchmark.txt)

Bộ Standard gồm 10 cuộc hội thoại, 101 lượt đầu vào và 14 câu hỏi kiểm tra trí nhớ. Bộ Stress gồm một cuộc hội thoại dài, 16 lượt đầu vào và ba câu hỏi. Mỗi bộ bắt đầu với agent mới và thư mục trạng thái tạm riêng. Hai agent nhận cùng dữ liệu theo cùng thứ tự. Sau mỗi cuộc hội thoại, từng câu hỏi kiểm tra được đặt trong một thread mới.

Recall và quality được tính cho từng câu hỏi rồi lấy trung bình. Câu trả lời và các chuỗi kỳ vọng được chuẩn hóa Unicode NFC và so khớp bằng `casefold()`. Recall bằng 1 nếu khớp đủ, 0,5 nếu khớp một phần và 0 nếu không có mục nào khớp. Quality bằng `5 × số mục khớp / tổng số mục kỳ vọng`. Với danh sách kỳ vọng rỗng, cả hai điểm bằng 0.

*Agent tokens only* cộng số token ước lượng của mỗi tin nhắn đầu vào và lời đáp đúng một lần. *Prompt tokens processed* cộng toàn bộ ngữ cảnh agent đọc ở từng lượt, kể cả phần lịch sử được đọc lại. Hai chỉ số này và số lần nén đều tính cả lượt hỏi kiểm tra. *Memory growth (bytes)* là tổng chênh lệch kích thước các tệp hồ sơ trước và sau mỗi bộ dữ liệu. [Mã benchmark](../../lab/src/benchmark.py)

## Phân tích và test CP5

Trên Standard, Advanced trả lời đủ thông tin ở 14/14 câu hỏi chéo phiên nhờ hồ sơ người dùng. Baseline bắt đầu mỗi câu hỏi với lịch sử rỗng nên có recall bằng 0. Cả hai agent đều chưa cần nén ở bộ này. Advanced xử lý thêm 8.778 token ngữ cảnh (81,0%) do phải đọc lại hồ sơ và các lời đáp dài hơn. Hồ sơ cuối bộ Standard chiếm 459 byte.

Trên Stress, Advanced trả lời đủ 3/3 câu hỏi, hồ sơ chiếm 374 byte. Sau 11 lần nén, tổng số token ngữ cảnh thấp hơn Baseline 12.220 token (57,6%). Để đo riêng tác dụng của việc nén, phép đối chứng giữ nguyên Advanced và tăng `COMPACT_THRESHOLD_TOKENS` từ 600 lên 1.000.000.000. Khi đó số lần nén giảm về 0, số token ngữ cảnh tăng từ 8.981 lên 22.689, còn recall vẫn bằng 1. Phép đo sử dụng số token ước lượng theo ký tự.

Điểm quality đạt 5/5 trên Stress nhưng ba câu hỏi của bộ này chỉ kiểm tra tên, nơi ở, nghề và cách trả lời. Khi đọc hồ sơ, có thể thấy cụm “kiểu khái quát này vì nó giúp biến news thành pattern” được ghi vào trường mối quan tâm kỹ thuật. Đây là một nhận xét theo ngữ cảnh mà bộ trích đã nhận nhầm thành sở thích lâu dài. Phép so khớp chuỗi cũng có thể cho điểm một câu trả lời chứa cả giá trị cũ lẫn giá trị mới. Ngoài ra, bản tóm tắt chỉ giữ các trích đoạn ngắn nên có thể mất chi tiết, chẳng hạn một con số ở cuối đoạn.

Bốn test cá nhân sử dụng dữ liệu ngoài hai bộ benchmark. Test thứ nhất sửa chữ “Vinh” xuất hiện hai lần trong hồ sơ và kiểm tra chỉ lần đầu được thay. Test thứ hai nén nhiều lần cuộc trò chuyện về làm bánh, sau đó kiểm tra tên “Thảo Vy”, thứ tự hai tin cuối và trạng thái độc lập của thread khác. Test thứ ba cho An Chi đính chính địa chỉ từ Hội An sang Quy Nhơn, thêm một câu đùa và một câu hỏi nhắc địa chỉ cũ, rồi kiểm tra hồ sơ và lời đáp sau khi tạo lại Advanced. Test thứ tư cho hai agent đọc cùng một chuỗi ghi chép khảo sát dài, đối chiếu tổng token với từng lời hỏi, lời đáp và kiểm tra khả năng nhớ tên ở cuối phiên. Toàn bộ 51 test đều đạt, gồm 20 test hạ tầng, 27 test chấm tự động và 4 test cá nhân. [Test cá nhân](../../lab/tests/student/test_agents.py) · [Log autograder](../../lab/results/pytest-core.txt) · [Log test cá nhân](../../lab/results/pytest-student.txt)

Trong quá trình chuẩn bị, quy tắc bỏ qua `.vscode/` làm thay đổi checksum của `.gitignore`, một tệp được khóa theo đề. Quy tắc này được chuyển sang `.git/info/exclude` và `.gitignore` được khôi phục theo bản gốc. Lần kiểm tra sau đó xác nhận 39/39 tệp khớp checksum.

## Bonus và tự đánh giá

Phần bắt buộc tự đánh giá **99/100 điểm**. Điểm C1–C5 lần lượt là 5/5, 10/10, 15/15, 10/10 và 15/15. C6 đạt 9/10 do bộ trích còn nhận nhầm một nhận xét thành sở thích kỹ thuật. C7 và C8 mỗi mục đạt 10/10 cho cách tính chỉ số và giao thức benchmark. C9 đạt 5/5 cho bốn test cá nhân. C10 đạt 10/10 cho báo cáo và bằng chứng thực nghiệm.

Phần bonus không thực hiện. B1 đạt 0/3, B2 đạt 0/3 và B3 đạt 0/4, tổng **0/10 điểm**.

## AI, tài liệu tham khảo và khó khăn

Codex hỗ trợ đọc yêu cầu, triển khai các lớp bộ nhớ, viết test và benchmark, chạy phép đo và biên soạn báo cáo. Kết quả được kiểm chứng bằng bộ test cố định, bốn test cá nhân, hai lần chạy benchmark độc lập và phép đối chứng thay đổi ngưỡng nén. Công thức chấm và phạm vi phép đo được đối chiếu với tài liệu của bài. [Hợp đồng phép đo](../../docs/contracts.md) · [Tiêu chí chấm điểm](../../docs/RUBRIC.md)

Khó khăn chính là xác định dữ kiện nào còn hiệu lực khi người dùng nhắc lại thông tin cũ. Trong ca đổi địa chỉ, tiêu chí kiểm tra gồm cả hai điều kiện: Quy Nhơn phải xuất hiện trong hồ sơ và lời đáp, còn Hội An phải được loại khỏi cả hai. Kiểm tra riêng từng điều kiện giúp phát hiện trường hợp agent trả về đồng thời hai địa chỉ.
