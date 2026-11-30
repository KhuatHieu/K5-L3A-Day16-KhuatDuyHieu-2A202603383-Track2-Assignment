# Báo cáo Day 16 · Triển khai chatbot trên cloud

Học viên: Khuất Duy Hiếu · 2A202603383 · Track 2

## Lượt chạy

| Trường | Giá trị |
| --- | --- |
| Cloud và cách triển khai | AWS · Terraform (`./aws/lab.sh deploy-tf v1`) |
| Tên lab và Region | `day16-khuathieu-tf` · `ap-southeast-1` (Singapore) |
| Release, provider và model | `v1` · `openai` · `gpt-6-luna` |
| Image digest | `sha256:520ed02d692e083d01cce7b21166b2abca51fe12c589ee6e770d9f6b648e19fe` |

Hạ tầng do Terraform tạo: VPC, 2 public subnet, Internet Gateway, route table, security group, ECR repository, CloudWatch log group `/ecs/day16-khuathieu-tf`, ECS cluster, IAM execution role, task definition `day16-khuathieu-tf:1` (Fargate, 0.25 vCPU / 512 MiB) và ECS service `chatbot`. Key được lưu trong SSM Parameter Store dạng `SecureString`. Account ID được che bằng `<acct>`.

## Deploy và kiểm chứng API

Dòng xác nhận deploy:

```text
Apply complete! Resources: 3 added, 0 changed, 0 destroyed.

Outputs:

ecs_cluster = "day16-khuathieu-tf"
log_group = "/ecs/day16-khuathieu-tf"
repository_url = "<acct>.dkr.ecr.ap-southeast-1.amazonaws.com/day16-khuathieu-tf"
task_definition = "arn:aws:ecs:ap-southeast-1:<acct>:task-definition/day16-khuathieu-tf:1"
Deployed v1 (sha256:520ed02d692e083d01cce7b21166b2abca51fe12c589ee6e770d9f6b648e19fe). Run aws/lab.sh endpoint to get the task URL.
```

ECS service `chatbot`: `ACTIVE`, running 1/1, sự kiện `(service chatbot) has reached a steady state.`. Task chạy image theo digest `…/day16-khuathieu-tf@sha256:520ed02d…48e19fe`.

Kết quả `./aws/lab.sh verify` (gọi `/healthz`, `/version`, `/chat`):

```text
DAY16_SMOKE {"status": "ok", "version": "v1", "model": "gpt-6-luna", "provider": "openai", "request_id": "737a69f06ffc473882eb9f69a8d235bf", "reply": "Theo ghi chú Day 16, có hai hướng triển khai:\n\n- **AWS:** Đưa image lên **ECR**, dùng **ECS** lập lịch dịch vụ, **Fargate** cung cấp tài nguyên chạy và **CloudWatch** nhận log.\n- **Google Cloud:** Đưa image lên **Artifact Registry**, dùng **Cloud Run** chạy container và **Cloud Logging** nhận log."}
```

## Đối chiếu log

Log từ CloudWatch Logs, log group `/ecs/day16-khuathieu-tf`, stream `ecs/chatbot/20c306b3600d4eaf8fb7de9b475965c0`:

```text
2026-11-30T09:57:14Z ecs/chatbot/20c306b3600d4eaf8fb7de9b475965c0 INFO:     agent_ready version=v1 provider=openai model=gpt-6-luna
2026-11-30T09:58:43Z ecs/chatbot/20c306b3600d4eaf8fb7de9b475965c0 INFO:     chat_ok request_id=737a69f06ffc473882eb9f69a8d235bf version=v1 latency_ms=13535 tool_calls=3
```

- `request_id=737a69f06ffc473882eb9f69a8d235bf` khớp với response của `verify`.
- Release: `v1`.
- `tool_calls=3`: agent gọi tool `lookup_lab_topic` ba lần trước khi trả lời. Latency 13 535 ms.

## Danh tính, đường request và secret

- **Danh tính deploy:** IAM user `khuathieu` (AWS CLI profile `default`). Danh tính này chạy Terraform để tạo VPC, ECS, ECR, IAM role, log group. Nó cũng đăng nhập ECR và push image, và ghi key vào SSM Parameter Store. Danh tính này chỉ dùng trên máy học viên và không đi vào container.
- **Danh tính runtime:** IAM role `day16-khuathieu-tf-execution`. Trust policy chỉ cho `ecs-tasks.amazonaws.com` assume, có điều kiện `aws:SourceAccount`. ECS/Fargate dùng role này để pull image từ ECR, ghi log vào CloudWatch, và đọc đúng một SSM parameter chứa key qua inline policy `ReadChatbotKey` (`ssm:GetParameters`). Task không có task role (`taskRoleArn = null`), nên code trong container không có quyền gọi AWS API.
- **Key:** key nằm trong SSM Parameter Store, dạng `SecureString`, tại `/day16/terraform/day16-khuathieu-tf/<owner>/llm-api-key/openai`. Task definition chỉ chứa ARN trong `secrets[].valueFrom`. Khi task khởi động, ECS agent dùng execution role đọc parameter và đưa giá trị vào biến môi trường `LLM_API_KEY`. Key không có trong image, task definition hay log. `LLM_PROVIDER`, `LLM_MODEL` và `APP_VERSION` là biến môi trường thường.
- **Đường request:** máy học viên → Internet → Internet Gateway → public IP của task Fargate (public subnet, `awsvpc`) cổng 8080. Security group chỉ mở TCP 8080 cho IPv4 `/32` của máy học viên. Request tiếp tục tới container (uvicorn/FastAPI) → LangChain agent → OpenAI API qua HTTPS 443 (egress chỉ mở 443). ECS health check gọi `/healthz` từ bên trong container.

## Dọn tài nguyên

Lệnh: `./aws/lab.sh destroy-tf` với `AWS_REGION=ap-southeast-1`, `LAB_NAME=day16-khuathieu-tf`.

```text
Destroy complete! Resources: 18 destroyed.
cleanup_ok lab=day16-khuathieu-tf
```

Kiểm tra lại sau khi dọn tại `ap-southeast-1`: không còn ECS cluster, ECR repository, VPC `day16*`, SSM parameter `/day16/` hay log group `/ecs/day16*`. IAM role `day16-khuathieu-tf-execution` trả `NoSuchEntity`. Terraform state còn 0 resource.

Lượt thử trước ở `ap-east-1` (xem mục dưới) cũng đã dọn bằng `./aws/lab.sh destroy-tf`. Terraform state của region đó còn 0 resource, và region đó không còn ECS cluster, ECR repository, VPC hay SSM parameter nào của lab.

## Phần tự chọn hoặc lỗi còn gặp

Không làm L4 (`v1 → v2 → v1`).

Các lỗi gặp trong lượt chạy và cách xử lý:

1. **GPT-6 không nhận function tools trên Chat Completions.** Khi gọi thử `gpt-6-luna` qua `/v1/chat/completions` có tool, API trả HTTP 400: `Function tools with reasoning_effort are not supported for gpt-6-luna in /v1/chat/completions. To use function tools, use /v1/responses or set reasoning_effort to 'none'.` Cách sửa: đặt `reasoning_effort="none"` cho `ChatOpenAI` ở nhánh `openai` trong `app/llm.py`. Đã chạy thử local với `smoke.py` và nhận `chat_ok … tool_calls=4` trước khi deploy.
2. **Region `ap-east-1` (Hong Kong) bị OpenAI chặn.** Lượt deploy đầu ở `ap-east-1` thành công: cùng digest `sha256:520ed02d…`, `/healthz` và `/version` trả 200. Nhưng `/chat` trả 502, và log ghi `chat_failed request_id=ed0db5ac9a5f4d44a54b3c71cfbc9bdb error_type=OpenAIPermissionDeniedError`. Cùng key và image chạy local vẫn trả lời bình thường, nên nguyên nhân được suy ra là OpenAI không phục vụ API từ Hong Kong. Đã dọn `ap-east-1` rồi deploy lại ở `ap-southeast-1`, và lượt này thành công.
3. **IP public của máy gọi luân phiên giữa hai địa chỉ (dual WAN).** Security group chỉ cho phép một `/32`, nên lần gọi `verify` sau đó bị `URLError` khi request đi ra bằng IP còn lại. Service trên cloud vẫn healthy. Bằng chứng ở trên lấy từ lần `verify` thành công.
