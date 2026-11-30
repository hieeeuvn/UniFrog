# Code review — UniFrog (nhánh `main`, 2026-11-30)

Review này dựa trên bằng chứng: đo kích thước code, grep các mẫu nguy hiểm trên
toàn bộ cây nguồn (trừ `.deps`, `build`, SDK), đọc sâu các điểm nóng và toàn bộ
phần overlay/pak mới thêm. Không phải review từng dòng: repo ~130k dòng C/H.

## Phạm vi và giới hạn

- Đã làm: thống kê cấu trúc; quét buffer/cấp phát/`system`/vòng lặp; kiểm tra
  chặn path traversal của ZIP và pak; đọc `unifrog_libretro_host.c`,
  `unifrog_achievements.c`, `unifrog_png.c`, `unifrog_zip_writer.c`,
  `frontend_archives.c`, `unifrog_presenter.c`, `unifrog_libretro_overlay.c`,
  `frontend_paks.c`, các workflow CI.
- Chưa làm: build đầy đủ (`make verify` bị chặn bởi dependency JS2300, xem F1),
  fuzz decoder, review từng dòng driver MMC/audio/media (mỗi file hàng chục
  nghìn dòng), đo hiệu năng trên thiết bị thật.
- Kết luận dưới đây là mức độ ưu tiên theo rủi ro, không phải danh sách lỗi đã
  xác nhận bằng test.

## Số liệu

| Khu vực | Tệp | Dòng |
| --- | --- | --- |
| `foundation/` | 60 | 25.912 |
| `components/` | 60 | 38.357 |
| `js2300/` | 7 | 4.941 |
| `include/` | 66 | 3.656 |
| `apps/` | 9 | 2.128 |
| `tools/` | 20 | 5.884 |
| `tests/host/` | 11 | 1.660 |

- 0 `TODO` / `FIXME` / `HACK` trong code C.
- 0 `system()` / `popen()`; `gets` chỉ xuất hiện trong comment.
- `strcpy` 3 chỗ: hai chỗ trong `unifrog_zip_writer.c` đều sau
  `malloc(strlen(src) + 1)`, một chỗ ở app host-only `apps/linux`. Không có
  tràn buffer.
- Tệp lớn nhất (không tính SDK): `components/media/.../unifrog_media.c` 321 KB,
  `foundation/.../unifrog_platform_storage.c` 150 KB,
  `components/libretro/src/unifrog_libretro_content.c` 84 KB,
  `js2300/src/unifrog_host/storage.c` 92 KB.

## Phát hiện, theo mức ưu tiên

### F1 — Build không tái lập được ngoài CI (Cao)

`config/options.mk:29` đặt `JS2300_URL ?= git@github.com:axgdev/frog2k-javascript.git`
(SSH). `make quick-check` và `make verify` đều đi qua `doctor`
(`Makefile:1084` → `tools/doctor.sh full`), mà doctor coi thiếu
`.deps/frog2k-javascript` là lỗi cứng. Hệ quả: máy không có SSH key tới GitHub
không chạy được sanity check; trong ba phiên làm việc gần đây toàn bộ kiểm tra
cục bộ phải thay bằng cross-compile thủ công + chờ CI.

Đề xuất: dùng HTTPS như SDK (`unifrog-hcrtos-sdk` đã là submodule), hoặc để
doctor coi JS2300 là optional và thêm target `quick-check-lite` (structure,
architecture, host checks) không cần JS2300.

### F2 — `unifrog_achievements_summary()` đọc thẻ mỗi lần gọi (Cao)

`components/libretro/src/achievements/unifrog_achievements.c:1129-1146` mở
`achievements/queue/unlocks.jsonl` và đếm `\n` bằng `fgetc` tới hết file, mỗi
lần gọi. Hàm này được gọi từ 4 chỗ trong quick menu và từ overlay pak. Trên thẻ
chậm, đó là một `fopen` + đọc tuần tự trong lúc game đang chạy.

Đề xuất: giữ `pending_count` trong state, tăng khi
`achievements_append_line()` (dòng ~641) ghi thành công, đặt lại sau khi queue
được flush; summary chỉ copy số đã đếm.

### F3 — Overlay: giới hạn số dải pixel (Trung bình, đã giảm nhẹ)

`unifrog_libretro_overlay.c` làm phẳng viền thành các dải ngang. Trước đây đệm
cứng `height * 4 + 16` và khi vượt thì bỏ im lặng. Đã nâng lên `height * 8 + 64`
và log `dropped_spans=` để lỗi hiện ra thay vì mất một phần viền không rõ
nguyên nhân. Cách đúng hơn là quét hai lượt (đếm rồi cấp phát chính xác), chi
phí chỉ một lần lúc load.

### F4 — CI pin action theo tag lớn (Trung bình)

`.github/workflows/*.yml` dùng `actions/checkout@v4`, `actions/cache@v4`,
`actions/upload-artifact@v4`, `softprops/action-gh-release@v2`. Với firmware
phát hành cho người dùng, nên pin theo commit SHA và bật Dependabot cho
`github-actions`.

### F5 — Khoá RetroAchievements nằm dạng chữ thường trên thẻ (Trung bình)

`tools/ra_sync.mjs` và `docs/retroachievements.md` lưu Web API key trong
`achievements/ra.ini`. Bất kỳ ai cầm thẻ đều đọc được. Không thể "mã hoá" có ý
nghĩa trên thiết bị không có khoá bí mật, nên cách xử lý thực tế là tài liệu hoá
rõ rủi ro, khuyến nghị dùng key riêng cho máy này và rotate khi mất thẻ — nên
ghi ngay trong `docs/retroachievements.md` phần cấu hình.

### F6 — Hai tệp quá lớn và churn cao (Trung bình)

50 commit gần nhất: `unifrog_media.c` +8.367 dòng thay đổi,
`unifrog_platform_storage.c` +4.059, `unifrog_libretro_content.c` +2.664,
`js2300/src/unifrog_host/storage.c` +2.502. Hai tệp đầu đã 150–321 KB. Ngoài ra
`js2300/src/unifrog_host/storage.c` chứa các hàm chẩn đoán `run_storage_*`
(`run_storage_full_test`, `run_storage_speed_matrix`, `run_storage_quick_modes`,
~700 dòng) được build vào firmware.

Đề xuất: tách media thành decode / feed / seek; tách storage thành profile +
retry + diagnostics; compile-gate phần `run_storage_*` sau một define
`UNIFROG_DEVELOPER_TOOLS`.

### F7 — Test chưa phủ phần mới (Trung bình)

11 bộ test host phủ foundation, policy libretro, frontend model/services/
controller. Không có test cho: parse `app.ini`/`overlay.ini`, danh sách overlay
pak, hàng đợi unlocks, hay ghép dải pixel của viền. Các phần này hiện chỉ được
kiểm bằng harness Node tạm (pak achievements) và mắt thường (viền).

Đề xuất: tách hàm parse thuần (không phụ thuộc gfx/PNG) ra file riêng rồi thêm
`tests/host/pak_test.c` và `overlay_test.c`; nối vào `make check`.

### F8 — `sprintf` tự viết trong shim module (Thấp)

`foundation/src/modules/unifrog_core_module_support.c:1275` tự cài `sprintf` cho
môi trường module. Đây là bề mặt libc mà core bên thứ ba gọi, nên có test định
dạng (`%d`, `%u`, `%x`, `%s`, `%p`, độ rộng, `%%`) và ghi chú giới hạn.

### F9 — Overlay vẽ sau khi present (Thấp)

Viền được vẽ vào buffer đang hiển thị sau `present`, nên có thể trễ một frame và
phải copy lại mỗi frame (~9k pixel với viền GBA). Nếu trên máy thấy tốn, hướng
tốt hơn là hook thời điểm presenter đổi buffer/kích thước để chỉ vẽ lại khi cần.

### F10 — Thiếu một chỗ ghi "giới hạn đã biết" (Thấp)

Không có `TODO` nào trong code (tốt), nhưng các giới hạn thật (auto-save đang
tắt, chưa cài pak từ ZIP, media chỉ chạy một số profile) nằm rải trong docs.
Một `docs/known-issues.md` ngắn sẽ dễ tra hơn.

## Đã sửa ngay trong review

1. Overlay chỉ gọi `unifrog_achievements_summary()` khi pak thật sự dùng token
   achievements/points/game, và giãn nhịp rebuild từ 500 ms lên **5 s** cho các
   token đó (2 s cho đồng hồ/pin). Giảm mạnh số lần đọc `queue/unlocks.jsonl`
   trong lúc chơi (F2).
2. Nâng giới hạn dải pixel của viền và log `dropped_spans=` thay vì bỏ im lặng
   (F3).

## Điểm mạnh đáng giữ

- Chống zip-slip đúng chỗ: `components/frontend/src/app/frontend_archives.c:43`
  từ chối tên entry chứa `..`, `\`, `:`; `unifrog_zip_writer.c` có
  `writer_reserve()` + `ZIP_ENTRY_MAX`, không ghi entry vô hạn.
- Decoder PNG có giới hạn `PNG_MAX_PIXELS`, kiểm tra tràn bằng `uint64_t` và
  kiểm tra `malloc` (xử lý ảnh từ thẻ là đầu vào không tin cậy).
- Ghi cấu hình/save/achievements theo kiểu atomic (file tạm + `rename`), không
  để lại file nửa vời khi mất điện.
- Watchdog theo pha có marker, panic record trước khi reset — phù hợp thiết bị
  không có debugger.
- Tách lớp rõ: `foundation` (nền tảng), `components` (frontend/libretro/media),
  `apps`, `js2300`; include công khai trong `include/unifrog`.
- Kỷ luật tài liệu tốt: 38 tệp `docs/`, có `AGENTS.md` mô tả hợp đồng build.
- 6 workflow CI, host check + sanitizer, và bản phát hành có `SHA256SUMS`.

## Thứ tự nên làm tiếp

| # | Việc | Lợi ích | Công |
| --- | --- | --- | --- |
| 1 | JS2300 qua HTTPS/submodule + `quick-check-lite` | Build/kiểm tra chạy được ngoài CI | Nhỏ |
| 2 | Cache `pending_count` trong achievements | Bỏ đọc thẻ trong lúc chơi | Nhỏ |
| 3 | Pin SHA cho action CI | Giảm rủi ro chuỗi cung ứng | Nhỏ |
| 4 | Test cho parse pak/overlay + queue | Khoá hành vi phần mới | Vừa |
| 5 | Tách `unifrog_media.c` / `unifrog_platform_storage.c` | Giảm rủi ro khi sửa | Lớn |
| 6 | Compile-gate `run_storage_*` | Giảm size + bề mặt | Nhỏ |

## Follow-up ideas (brainstorm)

Chưa làm, chỉ là danh sách để chọn. Effort: S = vài chục dòng, M = một buổi,
L = phải tách file/đổi kiến trúc.

**Build & tooling**

1. Pin action CI theo SHA + bật Dependabot cho `github-actions` (F4). — S
2. Đưa `frog2k-javascript` thành submodule như SDK để bỏ hẳn nhánh clone tay
   trong `deps-js2300`. — M
3. Pre-commit hook chạy `make quick-check-lite` (đã có target, chỉ cần cài). — S
4. `make dep-status` in luôn lệnh cài còn thiếu thay vì chỉ báo thiếu. — S
5. `make doctor` phân biệt "thiếu dependency bắt buộc" và "thiếu tuỳ chọn",
   để CI/local cùng một semantics. — S

**Hiệu năng**

6. Overlay: chỉ blit lại viền khi presenter đổi buffer hoặc kích thước khung
   hình, thay vì copy mỗi frame (F9). — M
7. Nén viền lúc load (RLE theo dải) thay vì giữ cả mảng pixel + span: giảm RAM
   cho 12 viền, đổi lại tốn CPU khi vẽ. — M
8. Đo chi phí overlay bằng perf marker sẵn có, in ra trong log chẩn đoán để
   biết viền nào đáng tối ưu. — S
9. Rà lại các hàm `unifrog_achievements_*` khác xem còn chỗ nào chạm thẻ mỗi
   frame (summary đã cache). — S

**UX frontend**

10. Tự chọn viền theo hệ máy (core → overlay) với tuỳ chọn "Auto", khỏi phải
    chọn tay trong Config → Custom → Game Overlay. — M
11. Hiện thumbnail viền ngay trong menu chọn (dùng chính `frame.png`). — M
12. Toast achievement thêm tên game/điểm tổng, và hiện "N pending uploads"
    trong quick menu khi queue > 0. — S

**Độ bền dữ liệu**

13. Kiểm tra `achievements_append_line` có `fflush`/`fsync` trước khi đánh dấu
    earned; nếu chưa thì thêm để mất điện không làm mất unlock đã báo. — S
14. Cảnh báo sớm khi thẻ gần đầy trước khi ghi save/queue (hiện chỉ báo khi ghi
    lỗi). — M
15. Nút "xoá queue đã upload" trong quick menu cho người không dùng điện thoại
    để sync. — S

**An toàn & test**

16. Giới hạn kích thước `overlay.ini`/`frame.png` để thẻ lỗi không treo UI. — S
17. Test parse `overlay.ini` + ghép dải viền, và test `quick-check-lite` trên
    runner không có SSH key (F7). — M
18. Fuzz nhẹ decoder PNG với corpus ảnh hỏng (bit-flip từ ảnh hợp lệ). — M

**Tài liệu**

19. `docs/known-issues.md` gom các giới hạn đang nằm rải rác (F10). — S
20. `docs/app-paks.md`: schema đầy đủ của `overlay.ini` (`image`, `position`,
    `line1..4`, các token) + một pak ví dụ tối thiểu. — S
