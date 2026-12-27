import 'dart:io' show Platform;

import 'package:flutter/foundation.dart';
import 'package:flutter/painting.dart' show Color;
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:flutter_timezone/flutter_timezone.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:timezone/data/latest_all.dart' as zones;
import 'package:timezone/timezone.dart' as zoned;

/// The daily Morning Brief reminder, scheduled on the device itself.
class BriefReminder {
  static const hours = [6, 7, 8, 9, 10];
  static const _key = 'brief_reminder_hour';
  static const _id = 1;
  static final _plugin = FlutterLocalNotificationsPlugin();

  /// Increases each time the reader opens the app from the reminder.
  static final opened = ValueNotifier<int>(0);
  static bool _ready = false;

  static bool get supported =>
      !kIsWeb && (Platform.isAndroid || Platform.isIOS);

  static int? savedHour(SharedPreferences storage) {
    final hour = storage.getInt(_key);
    return hours.contains(hour) ? hour : null;
  }

  static Future<void> _prepare() async {
    if (_ready) return;
    zones.initializeTimeZones();
    await _plugin.initialize(
      settings: const InitializationSettings(
        android: AndroidInitializationSettings('ic_notification'),
        iOS: DarwinInitializationSettings(
          requestAlertPermission: false,
          requestBadgePermission: false,
          requestSoundPermission: false,
        ),
      ),
      onDidReceiveNotificationResponse: (_) => opened.value++,
    );
    _ready = true;
  }

  /// Runs at app start: handles a tap that launched the app, and keeps the
  /// reminder at the chosen local hour after travel or an app update.
  static Future<void> restore(SharedPreferences storage) async {
    if (!supported) return;
    try {
      await _prepare();
      final launch = await _plugin.getNotificationAppLaunchDetails();
      if (launch?.didNotificationLaunchApp == true) opened.value++;
      final hour = savedHour(storage);
      if (hour != null) await _schedule(hour);
    } catch (error) {
      debugPrint('Reminder unavailable: ${error.runtimeType}');
    }
  }

  static Future<bool> _allowed() async {
    if (Platform.isIOS) {
      return await _plugin
              .resolvePlatformSpecificImplementation<
                IOSFlutterLocalNotificationsPlugin
              >()
              ?.requestPermissions(alert: true, sound: true) ??
          false;
    }
    return await _plugin
            .resolvePlatformSpecificImplementation<
              AndroidFlutterLocalNotificationsPlugin
            >()
            ?.requestNotificationsPermission() ??
        false;
  }

  static zoned.TZDateTime nextAt(int hour, zoned.TZDateTime now) {
    final today = zoned.TZDateTime(
      now.location,
      now.year,
      now.month,
      now.day,
      hour,
    );
    return today.isAfter(now)
        ? today
        : zoned.TZDateTime(
            now.location,
            now.year,
            now.month,
            now.day + 1,
            hour,
          );
  }

  static Future<void> _schedule(int hour) async {
    final name = (await FlutterTimezone.getLocalTimezone()).identifier;
    final now = zoned.TZDateTime.now(zoned.getLocation(name));
    await _plugin.zonedSchedule(
      id: _id,
      title: 'Your Morning Brief is ready',
      body: 'The developer and AI news worth knowing today.',
      scheduledDate: nextAt(hour, now),
      notificationDetails: const NotificationDetails(
        android: AndroidNotificationDetails(
          'morning_brief',
          'Morning Brief',
          channelDescription: 'One reminder each morning',
          color: Color(0xFFB74420),
        ),
        iOS: DarwinNotificationDetails(),
      ),
      // A few minutes' drift is fine and needs no exact-alarm permission.
      androidScheduleMode: AndroidScheduleMode.inexactAllowWhileIdle,
      matchDateTimeComponents: DateTimeComponents.time,
    );
  }

  /// Returns false when the reader or the system does not allow notifications.
  static Future<bool> enable(SharedPreferences storage, int hour) async {
    if (!supported) return false;
    await _prepare();
    if (!await _allowed()) return false;
    await _schedule(hour);
    await storage.setInt(_key, hour);
    return true;
  }

  static Future<void> disable(SharedPreferences storage) async {
    await storage.remove(_key);
    if (!supported) return;
    await _prepare();
    await _plugin.cancel(id: _id);
  }
}
