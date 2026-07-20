from pathlib import Path

from dm_quant_api_client import DMQuantApiClient


ROOT = Path(__file__).resolve().parents[1]
CREDENTIAL_FILE = ROOT / "dmapi.txt"


def load_credentials() -> tuple[str, str]:
    lines = [line.strip() for line in CREDENTIAL_FILE.read_text(encoding="utf-8-sig").splitlines() if line.strip()]
    if len(lines) != 2:
        raise ValueError("dmapi.txt 必须包含两行：第一行 app_key，第二行 app_secret")

    def value_only(line: str) -> str:
        for delimiter in ("：", ":", "="):
            if delimiter in line:
                return line.split(delimiter, 1)[1].strip()
        return line

    app_key, app_secret = value_only(lines[0]), value_only(lines[1])
    if not app_key or not app_secret:
        raise ValueError("dmapi.txt 中的 app_key 或 app_secret 为空")
    return app_key, app_secret


def main() -> None:
    app_key, app_secret = load_credentials()
    client = DMQuantApiClient(app_key=app_key, app_secret=app_secret, pythonic=True)
    result = client.post_data(
        data={"security_id_list": ["232480008.IB"]},
        api_path="/dm-quant-func-service/api/v1/bond/basic-info/info",
    )

    print("DM SDK 初始化成功")
    if hasattr(result, "shape") and hasattr(result, "columns"):
        print(f"接口调用成功：rows={result.shape[0]}, cols={result.shape[1]}")
        print("返回字段：" + ", ".join(str(column) for column in result.columns[:12]))
        safe_fields = [field for field in ["security_id", "sec_short_name", "issuer_name"] if field in result.columns]
        if safe_fields and not result.empty:
            print(result.loc[:, safe_fields].head(1).to_string(index=False))
    else:
        print(f"接口调用成功：result_type={type(result).__name__}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        try:
            key, secret = load_credentials()
            message = str(exc).replace(key, "[REDACTED]").replace(secret, "[REDACTED]")
        except Exception:
            message = str(exc)
        raise SystemExit(f"DM 连接失败：{type(exc).__name__}: {message}") from None
