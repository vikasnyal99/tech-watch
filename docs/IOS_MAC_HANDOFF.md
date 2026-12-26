# TechWatch iOS: Mac handoff

This is a source handoff, not a signed app, IPA, or App Store-ready build. The source archive preserves the working iOS project, Flutter source and assets; it excludes build output, credentials and generated local configuration.

## Current blockers

- The AppIcon asset is the Flutter template and must be replaced with an approved TechWatch icon before submission. The launch image is a blank template and needs device review.
- The bundle ID `com.zivantaai.techwatch` is provisional. Confirm availability/ownership and select the correct Apple Developer team in Xcode. This repository contains no signing credentials.
- No iOS archive, installation, physical-device validation, TestFlight upload, or Apple review has been performed.
- Push notifications are not implemented. Do not advertise them as a working feature.
- Review publisher rights, the privacy policy, privacy declarations, and the support contact before submission. The live privacy page currently lists `admin@zivantaai.com`; verify that the mailbox is monitored.

## On the Mac

1. Install Xcode 26 or later, the iOS SDK required by Apple at submission, and Flutter 3.47.8 or a verified compatible version. Run `flutter doctor -v` and complete Xcode's first-run setup.
2. Unzip the source archive. In Terminal, change into its `techwatch-mobile` folder and run:

   ```sh
   flutter pub get
   flutter analyze
   flutter test
   open ios/Runner.xcworkspace
   ```

3. In Xcode, open the Runner target. In Signing & Capabilities choose the owner's Apple Developer team and automatic signing; confirm or change the provisional bundle identifier to an identifier owned by that team. Replace the placeholder AppIcon assets with the approved TechWatch artwork.
4. Connect an iPhone, configure device trust and Developer Mode, and run the app from Xcode or `flutter run --release --dart-define=API_BASE_URL=https://techwatch.zivantaai.com`. Test onboarding, Trending, Feed, AI, links, sharing, Health, Saved, deletion, accessibility, poor connectivity and resume. If iPad remains supported, test its layouts and share popover too.
5. After the device checks pass, create a signed archive using Xcode or `flutter build ipa --release --dart-define=API_BASE_URL=https://techwatch.zivantaai.com`. Check the current version in `mobile/pubspec.yaml` (last observed `1.0.12+13`); choose a build number not previously uploaded for this bundle ID. If automatic export needs additional signing configuration, use Xcode Organizer to validate and upload the archive.
6. In App Store Connect create or select the app for that bundle ID; confirm seller identity, free/paid availability, real iOS screenshots, support URL, privacy URL, privacy answers, age rating and export compliance. Upload the archive and test through TestFlight. Do not choose “TestFlight Internal Only” if you intend to submit that same build to App Review.
7. Submit the tested build for App Review after the required listing information and rights checks are complete. Apple decides approval and timing.

Privacy policy: https://techwatch.zivantaai.com/privacy. Confirm a working, monitored support contact and appropriate publisher rights before submitting.

References: https://docs.flutter.dev/deployment/ios and https://developer.apple.com/app-store/review/.
