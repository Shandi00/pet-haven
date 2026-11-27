# Google 登入

登入頁與註冊頁的 Google 按鈕（前端 `GoogleLoginButton` 元件）用 Google 的彈出視窗取得 ID token，交給後端 `POST /api/auth/google/verify` 驗證，後端用 `google-auth` 套件確認 token 是發給本平台的用戶端 ID，再發放效期 7 天的平台 JWT。程式在 [backend/app/routers/auth.py](../../backend/app/routers/auth.py)。

- 第一次用 Google 登入會建立新帳號，`authProvider` 為 `google`；之後用同一個 Google 帳號登入會沿用這個帳號。
- Email 已經用密碼註冊、但沒驗證過 Email 時不自動綁定，回 409「這個 Email 已用密碼註冊，請用密碼登入」（註冊不驗證 Email，別人可能先用你的 Email 註冊）。
- 沒設定用戶端 ID 時，前端不顯示 Google 按鈕，後端回 503。
- 2026-11-28 移除「轉址」登入方式（`GET /api/auth/google`、`/api/auth/google/callback` 與前端 `/auth/callback`）：它把平台 JWT 放在網址上，會留在瀏覽器紀錄與伺服器記錄裡，也沒有防止偽造請求的 state 參數。

## 設定步驟

1. 在 [Google Cloud Console](https://console.cloud.google.com/) 建立或選擇專案。
2. 「API 和服務 → OAuth 同意畫面」：使用者類型選「外部」，填寫應用程式名稱與聯絡 email。測試模式下，要把測試用的 Google 帳號加入「測試使用者」。
3. 「API 和服務 → 憑證 → 建立憑證 → OAuth 用戶端 ID」，類型選「網頁應用程式」：
   - 授權的 JavaScript 來源：`http://localhost:3000`（正式環境另外加入正式網域）
   - 不需要設定重新導向 URI，也不需要用戶端密鑰。
4. 前後端填入同一個用戶端 ID：

   backend/.env

   ```env
   GOOGLE_CLIENT_ID=<client-id>.apps.googleusercontent.com
   ```

   frontend/.env

   ```env
   REACT_APP_GOOGLE_CLIENT_ID=<client-id>.apps.googleusercontent.com
   ```

5. 重新啟動前後端（前端環境變數只在啟動時讀取）。新憑證可能要等幾分鐘才生效。

## 驗證

開啟 http://localhost:3000/login，應該看到「使用 Google 帳戶登入」按鈕；按下後選擇帳號，登入後依角色導向個人或收容所儀表板。註冊頁的按鈕是「使用 Google 帳戶註冊」，流程相同。

## 常見問題

| 錯誤 | 原因與處理 |
| --- | --- |
| `401 invalid_client`／The OAuth client was not found | 用戶端 ID 錯誤、用戶端已刪除，或憑證剛建立尚未生效。重新複製並確認前後端使用同一個用戶端 ID。 |
| `origin_mismatch`／按鈕顯示錯誤 | 目前網址不在「授權的 JavaScript 來源」；協定、主機、埠號都必須完全相同。 |
| `access_denied`／無法登入測試帳號 | 同意畫面在測試模式，該帳號未加入測試使用者。 |
| 按鈕沒有出現 | frontend/index.html 需載入 `https://accounts.google.com/gsi/client`；確認 `REACT_APP_GOOGLE_CLIENT_ID` 已設定並重啟前端，查看瀏覽器主控台錯誤。 |
| 後端回 500「Google verification failed」 | 前後端的用戶端 ID 不一致，或電腦時間不同步導致 token 被判定過期。 |
