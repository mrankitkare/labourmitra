# LabourMitra Customer

## Run locally with the Flask backend

1. Start the Flask backend from the sibling `labourmitra` directory, using its
   existing local database and environment configuration:

   ```powershell
   cd C:\develop\projects\labourmitra
   flask --app app run --host=0.0.0.0 --port=5000
   ```

2. From this Flutter project, run on an Android emulator:

   ```powershell
   cd C:\develop\projects\labourmitra_customer
   flutter run --dart-define=API_BASE_URL=http://10.0.2.2:5000
   ```

   For a physical device, replace `10.0.2.2` with the development machine's
   LAN IP. For an iOS simulator, use `http://127.0.0.1:5000`. The base URL is
   centralized in `lib/api_service.dart`; release builds should use HTTPS.
   Cleartext HTTP is enabled only in Android debug/profile manifests.

3. Open **Profile**, scroll to the bottom, and choose **Sign in**. Use a
   customer mobile number and password. The Flutter client obtains the CSRF
   token from Flask's login page, posts to the existing session login route,
   and persists the session cookie. Server bookings are shown in **My
   Bookings** and refresh every 10 seconds.

## Backend API requirement

The Flask backend currently has no JSON endpoint to list a customer's bookings.
It exposes the HTML page `GET /customer/bookings` and the JSON status endpoint
`GET /api/matching/<booking_id>`, which requires a customer session and returns
the current status. Until the backend adds the endpoint below, the app displays
a clear missing-endpoint message and keeps its existing local preview UI.

The Flutter client expects a session-protected:

```text
GET /api/customer/bookings
```

with JSON shaped as either an array or `{ "bookings": [...] }`; each record
needs an integer `id` and may include `category`, `service_type`,
`booking_date`, `booking_status`, `payment_status`, and `labour_name`. The app
uses each integer `id` with the existing matching-status endpoint.

## Validate

```powershell
flutter analyze
flutter test
```
