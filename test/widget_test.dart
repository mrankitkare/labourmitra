import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:labourmitra_customer/app_localization.dart';
import 'package:labourmitra_customer/main.dart';

void main() {
  testWidgets('language setting translates app labels and persists', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    try {
      await AppLanguageController.setLanguage(AppLanguage.hindi);
      await tester.pumpWidget(
        ValueListenableBuilder<Locale>(
          valueListenable: AppLanguageController.locale,
          builder: (context, locale, _) => MaterialApp(
            locale: locale,
            home: const Scaffold(body: AppText('Clear choices. No surprises.')),
          ),
        ),
      );
      expect(
        find.text('स्पष्ट विकल्प। कोई छिपा हुआ शुल्क नहीं।'),
        findsOneWidget,
      );

      await AppLanguageController.setLanguage(AppLanguage.marathi);
      await tester.pump();
      expect(
        find.text('स्पष्ट पर्याय. कोणतेही आश्चर्यकारक शुल्क नाही.'),
        findsOneWidget,
      );
      expect(
        (await SharedPreferences.getInstance()).getString('app_language'),
        'mr',
      );
      expect(
        AppTranslations.translate('Book 2 Days • ₹900', const Locale('hi')),
        'बुक करें 2 दिन • ₹900',
      );
    } finally {
      await AppLanguageController.setLanguage(AppLanguage.english);
    }
  });

  testWidgets('home opens a service and saves a booking preview', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const LabourMitraApp());
    await tester.pumpAndSettle();

    expect(find.text('Location'), findsOneWidget);
    expect(find.text('SOS'), findsNothing);

    final service = find.text('Daily Helper');
    await tester.drag(find.byType(CustomScrollView), const Offset(0, -420));
    await tester.pumpAndSettle();
    await tester.tap(service);
    await tester.pumpAndSettle();

    expect(find.text('One visit. Everything handled.'), findsOneWidget);
    await tester.enterText(find.byType(TextField).last, 'Gate code 42');
    final initialDate = DateUtils.dateOnly(DateTime.now());
    final requestedDate = DateUtils.dateOnly(
      DateTime.now().add(const Duration(days: 1)),
    );
    final localizations = MaterialLocalizations.of(
      tester.element(find.text('One visit. Everything handled.')),
    );
    await tester.ensureVisible(
      find.text(localizations.formatMediumDate(initialDate)),
    );
    await tester.pumpAndSettle();
    await tester.tap(find.text(localizations.formatMediumDate(initialDate)));
    await tester.pumpAndSettle();
    expect(find.byType(DatePickerDialog), findsOneWidget);
    final semantics = tester.ensureSemantics();
    final requestedDateLabel =
        '${localizations.formatDecimal(requestedDate.day)}, '
        '${localizations.formatFullDate(requestedDate)}';
    await tester.tap(find.bySemanticsLabel(requestedDateLabel));
    semantics.dispose();
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();

    await tester.tap(find.textContaining('Book 1 Day'));
    await tester.pumpAndSettle();

    expect(find.text('Booking Summary'), findsOneWidget);
    expect(
      find.textContaining(localizations.formatMediumDate(requestedDate)),
      findsWidgets,
    );
    expect(find.textContaining('Gate code 42'), findsWidgets);
    await tester.tap(find.text('Confirm Booking'));
    await tester.pumpAndSettle();

    expect(find.text('My Bookings'), findsWidgets);
    expect(find.text('Emergency help'), findsOneWidget);
    expect(find.textContaining('₹450'), findsWidgets);
    expect(find.textContaining('Gate code 42'), findsOneWidget);
    expect(
      find.textContaining(localizations.formatMediumDate(requestedDate)),
      findsOneWidget,
    );

    final rescheduledDate = DateUtils.dateOnly(
      DateTime.now().add(const Duration(days: 2)),
    );
    await tester.ensureVisible(find.text('Reschedule'));
    await tester.tap(find.text('Reschedule'));
    await tester.pumpAndSettle();
    expect(find.byType(DatePickerDialog), findsOneWidget);
    final rescheduleSemantics = tester.ensureSemantics();
    final rescheduledDateLabel =
        '${localizations.formatDecimal(rescheduledDate.day)}, '
        '${localizations.formatFullDate(rescheduledDate)}';
    await tester.tap(find.bySemanticsLabel(rescheduledDateLabel));
    rescheduleSemantics.dispose();
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(find.text('Choose a new arrival slot'), findsOneWidget);
    await tester.tap(find.text('02:00 PM'));
    await tester.pumpAndSettle();

    expect(find.textContaining('Rescheduled locally • demo'), findsOneWidget);
    expect(find.textContaining('02:00 PM'), findsOneWidget);
    expect(
      find.textContaining(localizations.formatMediumDate(rescheduledDate)),
      findsOneWidget,
    );

    await tester.ensureVisible(find.text('Cancel booking'));
    await tester.tap(find.text('Cancel booking'));
    await tester.pumpAndSettle();
    expect(find.text('Cancel booking?'), findsOneWidget);
    await tester.tap(find.text('Yes, cancel booking'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Cancelled locally • demo'), findsOneWidget);
    expect(find.text('Reschedule'), findsNothing);

    await tester.tap(find.text('Book again'));
    await tester.pumpAndSettle();
    expect(find.text('Book 1 Day • ₹450'), findsOneWidget);
  });

  testWidgets('home search filters the service cards', (tester) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const LabourMitraApp());
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).first, 'Electrician');
    await tester.pumpAndSettle();

    expect(find.text('Electrician'), findsWidgets);
    expect(find.text('Daily Helper'), findsNothing);
    await tester.tap(find.byTooltip('Add favourite'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Favourites'));
    await tester.pumpAndSettle();
    expect(find.text('Electrician'), findsWidgets);
  });

  testWidgets('backend sign-in controls live in the profile tab', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(const LabourMitraApp());
    await tester.pumpAndSettle();

    await tester.tap(find.byIcon(Icons.calendar_today_outlined));
    await tester.pumpAndSettle();
    expect(find.text('LabourMitra account'), findsNothing);

    await tester.tap(find.byIcon(Icons.person_outline_rounded));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('LabourMitra account'),
      240,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('LabourMitra account'), findsOneWidget);
    expect(find.text('Sign in'), findsOneWidget);
  });

  testWidgets('lower home banner caption is not clipped on phone width', (
    tester,
  ) async {
    SharedPreferences.setMockInitialValues({});
    tester.view.physicalSize = const Size(360, 800);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);

    await tester.pumpWidget(const LabourMitraApp());
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(
      find.text('Home and site services, planned around your day.'),
      120,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();

    expect(
      find.text('Home and site services, planned around your day.'),
      findsOneWidget,
    );
    expect(tester.takeException(), isNull);
  });
}
