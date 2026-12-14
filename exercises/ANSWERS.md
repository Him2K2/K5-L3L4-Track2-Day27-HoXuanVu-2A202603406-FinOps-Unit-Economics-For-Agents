# Bài làm Ngày 27 · FinOps

Họ tên: Hồ Xuân Vũ
Mã sinh viên: 2A202603406

> Trả lời ngắn gọn, dẫn số liệu bạn chạy được. Câu hỏi đầy đủ nằm trong README của từng bài.
>
> Kết quả chạy đi kèm: `ledger.txt` (bài 1), `showback.md` (bài 2), `pareto.csv` (bài 3), `gate_results.txt` (bài 7).
> `pytest -q`: 55 passed.

## Bài 1 · Unit economics

1. Per call: A (Sonnet) $0.0100, B (Haiku) $0.0005, tức B **rẻ hơn 20×**. Per resolved ticket: A $0.1652, B $0.6486, tức B **đắt hơn ≈3.9×**.
   Với B, tổng cost 100 ticket là $45.4, trong đó human escalation chiếm $45.0 (30 ticket × $1.50 ≈ **99%**);
   model call chỉ $0.20 và tool $0.20. Cost của B gần như toàn bộ là chi phí escalate sang người.
2. Gọi h là chi phí escalation/ticket. A: (3.00 + 0.20 + 8h)/92; B: (0.20 + 0.20 + 30h)/70.
   Cho bằng nhau: 70(3.2 + 8h) = 92(0.4 + 30h) → 187.2 = 2200h → **h ≈ $0.085**.
   Chỉ khi escalate sang người rẻ hơn ~8.5 cent/ticket thì Haiku mới hoà với Sonnet; trên mức đó Sonnet luôn rẻ hơn per resolved ticket.
3. "Requests served" và "per token" chỉ đo mẫu số đầu vào, không đo kết quả. Model rẻ hơn per token có thể cần nhiều call hơn
   (retry, loop dài hơn: B dùng 4 call/ticket so với 3) và giải quyết ít ticket hơn (70% so với 92%); phần thất bại bị đẩy sang
   chi phí người, không nằm trên hoá đơn LLM. Dashboard per token sẽ báo "giảm 20×" trong khi chi phí thực per outcome tăng gần 4×.
   Metric đúng phải là cost per **resolved** ticket, tính cả tool và human escalation.

## Bài 2 · Visibility & attribution

1. Report (chỉ prod) trả lời: **acme** tốn nhất, $0.1320 (40.8%), tiếp theo lawfirm $0.1160 (35.8%), startup_x $0.0487 (15.1%).
   Nhưng nhóm `(untagged)` là $0.0270 (8.3%), **lớn hơn khoảng cách acme − lawfirm ($0.016)**: nếu phần untagged thuộc về lawfirm
   thì thứ hạng đảo ngược. Vậy câu trả lời chỉ "chắc chắn" khi phần untagged nhỏ hơn chênh lệch giữa các tenant; ở đây phải báo kèm
   cảnh báo. Ngoài ra 5.8% spend prod thiếu tag bắt buộc (req-007 thiếu `user_id`, req-008 thiếu `feature`).
2. Luật ở gateway: (a) **tự điền** những tag suy ra được từ context đã xác thực (tenant lấy từ API key/team_id,
   user_id từ JWT, model từ request, env từ deployment) thay vì tin header client; (b) với tag không suy ra được
   (`feature`), request thiếu tag thì **từ chối ở môi trường dev/staging** và ở prod thì cho chạy nhưng gán
   `feature:unknown` + alert cho owner của API key, chuyển sang hard-reject sau một thời gian ân hạn. Như vậy không chặn nhầm
   request hợp lệ trong prod, nhưng `untagged_share` hội tụ về 0 vì key nào thiếu tag đều bị phát hiện và sửa.
3. Bắt đầu bằng **showback**: dữ liệu còn 8.3% untagged và tag mới bắt đầu được chuẩn hoá, nên chưa đủ tin cậy để xuất hoá đơn.
   Showback giúp các tenant/team quen với số liệu và tự sửa tag. Rủi ro: showback không có "răng", các team có thể đọc rồi bỏ qua
   nên không thay đổi hành vi; cần kèm owner, budget và review định kỳ, rồi chuyển sang chargeback khi untagged < ~2%.

## Bài 3 · Routing & cascade theo Pareto

1. Với gate 90%, ngưỡng được chọn là **0.6**: resolution 90.5%, escalate 17.4%, **$0.00199/resolved**.
   Baseline 100% Sonnet: 98.3%, $0.00819/resolved → tiết kiệm **≈ 76%** cost per resolved ticket.
2. Với `human_cost_usd=1.5`, mọi ticket không giải quyết được tốn $1.5, gấp ~500 lần một lần gọi Sonnet. Ngưỡng tối ưu (vẫn qua gate)
   chuyển thành **1.0** (escalate 100%, resolution 98.3%, $0.0345/resolved); ngưỡng 0.6 lúc này tốn $0.159/resolved.
   Thậm chí baseline gọi thẳng Sonnet ($0.0341/resolved) còn rẻ hơn mọi ngưỡng cascade. Lý do: khi chi phí thất bại lớn,
   resolution rate chi phối cost, và mỗi % resolution mất đi đắt hơn nhiều so với tiền model tiết kiệm được.
3. Không tính human cost, cascade đắt hơn Sonnet ở **ngưỡng 1.0** ($0.00860 so với $0.00819, +5%). Ở ngưỡng này mọi ticket
   đều escalate, nên mỗi ticket trả **cả** call Haiku lẫn call Sonnet mà resolution không hơn baseline. Nói chung cascade chỉ có lời
   khi tỉ lệ escalate đủ thấp để phần Haiku "lãng phí" trên ticket escalate nhỏ hơn phần tiết kiệm trên ticket Haiku tự xử lý
   (ở 0.9, escalate 70.7%, vẫn còn rẻ hơn nhờ Haiku rẻ hơn Sonnet 20×).
4. Trước khi lên production cần: (a) chạy lại trên **traffic thật** (shadow mode) để kiểm phân phối độ khó và việc confidence
   của Haiku có thực sự **calibrated** (confidence cao ⇔ đúng) hay không; (b) đo resolution theo từng segment (tenant, ngôn ngữ,
   loại ticket) vì gate trung bình 90% có thể che một segment tệ; (c) khoảng tin cậy của resolution rate (90.5% sát gate);
   (d) latency/TTFT p95 vì ticket escalate chịu 2 call nối tiếp; (e) canary/A-B có rollback và theo dõi drift khi model/prompt thay đổi.

## Bài 4 · Prompt caching

1. Hit rate hoà vốn (Sonnet): **20.8%** với TTL 5 phút (h = 0.25/1.20), **51.3%** với TTL 1 giờ (h = 1/1.95).
   Nên trả thêm cho TTL 1 giờ khi traffic thưa (khoảng cách giữa hai request cùng prefix > 5 phút, ví dụ ban đêm, tenant nhỏ,
   batch job rải rác) khiến TTL 5 phút hết hạn liên tục, và hit rate thực tế với TTL 1h vẫn trên 51%. Nếu traffic dày đặc
   (cache được refresh liên tục trong 5 phút) thì TTL 5 phút rẻ hơn.
2. Cache là **prefix match**: khoá cache là toàn bộ phần trước breakpoint. Đặt order ID (thay đổi mỗi request) lên đầu thì mỗi
   order là một prefix mới, chỉ hit khi cùng order quay lại (2 hit / 8 miss so với 9 hit / 1 miss khi prefix ổn định đứng trước).
   Mỗi miss vẫn **ghi** cache với hệ số 1.25× (hoặc 2×), nên ta trả write premium cho những entry gần như không bao giờ được đọc
   lại → cost còn cao hơn không cache (ứng viên này ở bài 7 tăng cost +11%).
3. Sau khi cache 80%: request $0.01004, trong đó output 500 token × $10/MTok = $0.005, tức **≈ 50%** cost (trước cache chỉ ≈ 23%).
   Đòn bẩy tiếp theo là **giảm output**: giới hạn `max_tokens`, yêu cầu câu trả lời ngắn/structured, hạn chế reasoning tokens;
   sau đó là routing (cascade sang model rẻ hơn), Batch API (−50%) cho việc không cần realtime, và semantic cache có guard.
4. (Lab, tuỳ chọn) Đã chạy bằng `ex04_prompt_caching/llama_prefix_experiment.py`, số liệu thô nằm trong `ex04_prompt_caching/llama_results.json`.
   Cấu hình: llama.cpp `llama-server` (build 13043, backend Vulkan), model **Qwen2.5-0.5B-Instruct Q4_K_M** (491 MB, nhẹ nhất trong
   các lựa chọn có context ≥ 8k), offload toàn bộ lên GPU GTX 1650 Ti 4 GB (`-ngl 99 -c 16384 -np 1`), `cache_prompt: true`.
   Prompt dựng giống `build_prompt`: system + policy + tools ≈ 7.9k token, cùng 10 order ID như phần mô phỏng; output 8 token.

   | Layout | Hit / miss | Token tái dùng | TTFT median (bỏ request đầu) |
   |---|---:|---:|---:|
   | Prefix ổn định trước | **9 / 1** | 89.7% | **84 ms** |
   | Order ID lên đầu | **2 / 8** | 20.0% | **11,266 ms** |

   - Hit/miss khớp đúng mô phỏng ở câu 2 (9/1 và 2/8). Với prefix ổn định trước, mỗi request chỉ phải prefill 29 token mới
     (7,936 token lấy từ KV cache). Với order ID lên đầu, mọi request mới chỉ dùng lại được 4 token (`Mã đơn: `), phải prefill lại
     7,961 token. Hai lần hit là A1 và B2 quay lại: llama-server khôi phục KV state của prompt đã gặp từ prompt cache trên RAM.
   - TTFT: hit khoảng 60–130 ms, miss khoảng 4.2–13.6 s (một lần lên tới 59.6 s). Như vậy layout sai làm TTFT chậm hơn **≈ 100×**.
     Tốc độ prefill giảm dần từ ~1,900 xuống ~600 token/s trong lúc chạy liên tục, nhiều khả năng do GPU laptop (50 W) bị
     throttle nhiệt/công suất và dùng chung với màn hình. Vì vậy con số tuyệt đối của miss dao động, nhưng chênh lệch hit/miss
     (2 bậc độ lớn) thì ổn định.
   - Kết luận: với self-host, prefix cache không giảm tiền theo token như API, nhưng giảm **compute prefill** và **TTFT** (ảnh hưởng
     trực tiếp tới SLO TTFT ở bài 7 và tới số GPU cần cho cùng throughput). Thứ tự prefix quyết định hit rate ở cả API lẫn self-host.

## Bài 5 · Semantic-cache trap

1. Ở ngưỡng 0.85: 8 hit, trong đó **7 false hit → false-hit rate 87.5%** (chỉ 1 hit đúng). Khách hỏi đơn #48291 nhận câu trả lời của
   đơn #48213: thông tin giao hàng/hoàn tiền sai, có thể huỷ nhầm đơn, đổi địa chỉ nhầm, lộ thông tin của khách khác (số điện thoại)
   hoặc áp mã giảm giá sai, vừa là lỗi dịch vụ vừa là sự cố quyền riêng tư.
2. Ở 0.95 không còn hit nào: false hit về 0 nhưng **paraphrase đúng cũng mất hết**, cache vô dụng (hit rate 0%). Hơn nữa near-miss
   SALE50/SALE20 đạt 0.930, cao hơn paraphrase tốt nhất (0.924): similarity không tách được hai lớp, nên không có ngưỡng nào vừa
   giữ paraphrase vừa loại near-miss. Vấn đề nằm ở tín hiệu, không phải ở ngưỡng.
3. Entity guard chỉ bắt token có chữ số. Nó bỏ sót: phủ định ("có" vs "không", "được" vs "không được"), ngày tháng/số viết bằng chữ
   ("thứ hai" vs "thứ ba", "hai món" vs "ba món"), tên riêng/sản phẩm/địa danh không có số ("iPhone Pro" vs "iPhone Pro Max",
   "Hà Nội" vs "Đà Nẵng"), đơn vị/so sánh ("trên" vs "dưới"), và ngữ cảnh người dùng (cùng câu "đơn của tôi" nhưng khác user).
   Cần thêm: không cache câu hỏi phụ thuộc dữ liệu cá nhân, key cache theo user/tenant, NER/slot extraction và LLM verifier.
4. Embedding thật nâng điểm paraphrase nhưng cũng hiểu near-miss là "cùng ý" (chỉ khác một con số), nên near-miss vẫn rất cao (thường
   > 0.95). Bẫy vì thế **nặng thêm**: người ta dễ tin ngưỡng 0.85–0.9 "an toàn" vì paraphrase hit tốt, trong khi false hit vẫn lọt.
   (Chưa đo với Gemini vì không dùng API key trong bài này.)

## Bài 6 · Log sampling

1. 50,000 log → giữ 8,538, **giảm 5.9×**; giữ 98/98 log ERROR. Cost log ở 1M log/ngày: $2.10 → $0.36/ngày.
   Thấp hơn 10–100× vì tập giả lập có tỉ lệ trace "phải giữ" cao: 567/5,000 trace (11.3%: WARN 5%, ERROR 2%, chậm >10s ~3.5%,
   cost >$1 ~0.9%) được giữ 100%, riêng phần này đã là 5,670 log, giới hạn mức giảm < 50,000/5,670 ≈ 8.8×. Ngoài ra mỗi trace
   có 60% log INFO được giữ 10%. Ở production, tỉ lệ lỗi/outlier thường thấp hơn nhiều và DEBUG nhiều hơn, nên mới đạt 10–100×.
2. Dùng chung `bucket(trace_id)` để quyết định **nhất quán theo trace**: một trace được chọn thì giữ đủ chuỗi INFO của nó (và với
   bucket < 1% thì giữ cả DEBUG), nên có thể đọc lại trọn một agent loop. Tung đồng xu riêng cho từng log sẽ giữ rải rác 10% bước của
   mọi trace → không trace nào đầy đủ để debug. Hash ổn định còn giúp nhiều service/collector cùng quyết định giống nhau mà không cần phối hợp.
3. Head sampling quyết định ngay khi trace **bắt đầu**, lúc chưa biết latency, cost hay có lỗi về sau. Nó sẽ bỏ ~90% trace chậm >10s và
   trace cost >$1 (đúng những outlier quan trọng nhất cho FinOps: agent loop chạy vòng, retry bùng nổ, context phình to), cũng như
   các lỗi xảy ra ở bước muộn. Tail sampling chờ trace kết thúc rồi mới quyết định nên giữ được chúng.
4. Giữ thêm pattern bình thường mà không vỡ ngân sách: (a) giữ 100% **metrics/aggregate** (đếm bước, latency, token, cost per trace)
   từ mọi trace, chỉ sample log chi tiết; (b) tăng tỉ lệ INFO cho một **slice** nhỏ (một tenant/feature/canary) hoặc theo thời gian có
   giới hạn (ví dụ 1 giờ debug); (c) dynamic/stratified sampling theo route, giữ tối thiểu N trace mỗi loại để route hiếm vẫn có mẫu;
   (d) đưa log đã sample vào tier lưu rẻ (archive/object storage, không index) và chỉ rehydrate khi cần; đặt budget/quota theo ngày.

## Bài 7 · Cut-validation gate

1. Rẻ nhất là **100% Haiku 5.5** ($0.00049/resolved, −94%). Nó FAIL vì eval 0.818 < min 0.90 (`eval_below_min`) và giảm 0.102 so với
   baseline 0.92, vượt mức cho phép 0.02 (`eval_regression`). Rẻ per call nhưng làm hỏng chất lượng (như bài 1 và 3, phần ticket
   không giải quyết được sẽ thành chi phí người). Ứng viên duy nhất PASS là **cascade ngưỡng 0.6** (eval 0.905, p95 latency 3900 ms,
   p95 TTFT 700 ms, −76% cost).
2. Scale-to-zero giảm 17% cost nhưng cold start đẩy p95 latency lên 9400 ms (SLO 4000) và p95 TTFT 8900 ms (SLO 800). Cách giữ phần lớn
   tiết kiệm: **scale-to-one/min-replica = 1** (hoặc warm pool nhỏ) thay vì về 0 ban đêm, kết hợp scheduled pre-warm trước giờ cao
   điểm; hoặc **fallback sang API** (Sonnet) cho request đến khi instance đang cold start, rồi chuyển lại khi đã ấm. Thêm tối ưu cold
   start (snapshot model, image nhỏ hơn, load weights từ disk cục bộ). Phần lớn tiết kiệm đến từ giờ thấp điểm, một replica nhỏ chỉ
   tốn một phần nhỏ của khoản đó.
3. Một "lần cắt cost" mà cost không giảm chỉ mang thêm rủi ro và độ phức tạp mà không có lợi ích, nên không được ship. Ở ứng viên order
   ID lên đầu, cost **tăng 11%** ($0.0091 so với $0.00819) vì trả write premium cho cache gần như không hit, dù eval và latency y hệt.
   Không có kiểm tra `no_savings`, thay đổi này sẽ PASS và âm thầm làm tăng hoá đơn. Gate phải xác nhận cả hai chiều: chất lượng không
   giảm **và** mục tiêu (tiết kiệm) thực sự đạt được.
4. Gắn vào **CI/CD** như một required check cho mọi PR đổi cấu hình router/ngưỡng cascade, model, prompt template, cache layout hoặc
   hạ tầng serving: pipeline chạy eval offline → sinh file candidate → chạy `gate.py` (exit 1 chặn merge/deploy). Chạy lại ở bước
   canary với số liệu thật trước khi rollout 100%, và định kỳ (nightly) để bắt drift. Quyền override thuộc về **owner của SLO/sản phẩm**
   (product/engineering lead) cùng FinOps lead, theo cơ chế two-person approval, có lý do ghi lại, thời hạn hết hiệu lực và kế hoạch
   rollback; người tạo thay đổi không tự override.
