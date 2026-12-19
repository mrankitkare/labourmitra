import 'dart:async';
import 'dart:convert';
import 'dart:ui';

import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:geolocator/geolocator.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api_service.dart';
import 'app_localization.dart';
import 'profile_module.dart';
import 'trust_booking_card.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Future.wait([AppLanguageController.load(), AppState.initialize()]);
  runApp(const LabourMitraApp());
}

/// LabourMitra's navy, warm-gold, and ivory color palette.
const Color kRoyalNavy = Color(0xFF0B132B);
const Color kRoyalGold = Color(0xFFC69214);
const Color kRoyalGoldSoft = Color(0xFFFDF8EC);
const Color kRoyalIvory = Color(0xFFFAF8F5);
const Color kRoyalBorder = Color(0xFFE6E0D4);

class LabourMitraApp extends StatelessWidget {
  const LabourMitraApp({super.key});

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<Locale>(
      valueListenable: AppLanguageController.locale,
      builder: (context, locale, _) => MaterialApp(
        title: 'LabourMitra',
        locale: locale,
        supportedLocales: const [Locale('en'), Locale('hi'), Locale('mr')],
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        debugShowCheckedModeBanner: false,
        theme: ThemeData(
          useMaterial3: true,
          colorScheme: ColorScheme.fromSeed(
            seedColor: kRoyalGold,
            primary: kRoyalNavy,
            secondary: kRoyalGold,
            brightness: Brightness.light,
          ),
          scaffoldBackgroundColor: kRoyalIvory,
          appBarTheme: const AppBarTheme(
            backgroundColor: kRoyalIvory,
            foregroundColor: kRoyalNavy,
            elevation: 0,
            centerTitle: false,
          ),
          filledButtonTheme: FilledButtonThemeData(
            style: FilledButton.styleFrom(
              backgroundColor: kRoyalNavy,
              foregroundColor: Colors.white,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(14),
              ),
            ),
          ),
        ),
        home: const LabourMitraMainShell(),
      ),
    );
  }
}

class ServiceModel {
  final String id;
  final String title;
  final String category;
  final String badgeText;
  final String headline;
  final String description;
  final int price1Day;
  final int price2Days;
  final int price3Days;
  final int strike1Day;
  final String imageAsset;
  final IconData fallbackIcon;

  const ServiceModel({
    required this.id,
    required this.title,
    required this.category,
    required this.badgeText,
    required this.headline,
    required this.description,
    required this.price1Day,
    required this.price2Days,
    required this.price3Days,
    required this.strike1Day,
    required this.imageAsset,
    required this.fallbackIcon,
  });

  int priceFor(int days) {
    if (days == 1) return price1Day;
    if (days == 2) return price2Days;
    return price3Days;
  }

  int savingsFor1Day() {
    final diff = strike1Day - price1Day;
    return diff > 0 ? diff : 0;
  }
}

class BookingSelection {
  final int days;
  final DateTime requestedDate;
  final String slot;
  final String shiftType;
  final List<String> addons;
  final int totalAmount;
  final String siteNote;

  const BookingSelection({
    required this.days,
    required this.requestedDate,
    required this.slot,
    required this.shiftType,
    required this.addons,
    required this.totalAmount,
    this.siteNote = '',
  });
}

class BookingModel {
  final int bookingId;
  final ServiceModel service;
  final int days;
  final int totalAmount;
  final DateTime requestedDate;
  final String slot;
  final String address;
  final String status;
  final String shiftType;
  final List<String> addons;
  final String siteNote;

  const BookingModel({
    required this.bookingId,
    required this.service,
    required this.days,
    required this.totalAmount,
    required this.requestedDate,
    required this.slot,
    required this.address,
    required this.status,
    this.shiftType = 'Standard Shift',
    this.addons = const [],
    this.siteNote = '',
  });

  BookingModel copyWith({
    DateTime? requestedDate,
    String? slot,
    String? status,
  }) {
    return BookingModel(
      bookingId: bookingId,
      service: service,
      days: days,
      totalAmount: totalAmount,
      requestedDate: requestedDate ?? this.requestedDate,
      slot: slot ?? this.slot,
      address: address,
      status: status ?? this.status,
      shiftType: shiftType,
      addons: addons,
      siteNote: siteNote,
    );
  }

  Map<String, Object?> toJson() => {
    'bookingId': bookingId,
    'serviceId': service.id,
    'days': days,
    'totalAmount': totalAmount,
    'requestedDate': requestedDate.toIso8601String(),
    'slot': slot,
    'address': address,
    'status': status,
    'shiftType': shiftType,
    'addons': addons,
    'siteNote': siteNote,
  };

  factory BookingModel.fromJson(Map<String, dynamic> json) {
    final serviceId = json['serviceId'] as String;
    final service = kCatalogue.firstWhere(
      (item) => item.id == serviceId,
      orElse: () => throw FormatException(
        'Unknown service "$serviceId" in saved booking.',
      ),
    );
    final rawBookingId = json['bookingId'];
    final bookingId = (rawBookingId is int
            ? rawBookingId
            : int.tryParse('$rawBookingId')) ??
        0;
    return BookingModel(
      bookingId: bookingId,
      service: service,
      days: json['days'] as int,
      totalAmount: json['totalAmount'] as int,
      requestedDate: DateTime.parse(json['requestedDate'] as String),
      slot: json['slot'] as String,
      address: json['address'] as String,
      status: json['status'] as String,
      shiftType: json['shiftType'] as String? ?? 'Standard Shift',
      addons: (json['addons'] as List<dynamic>? ?? []).cast<String>(),
      siteNote: json['siteNote'] as String? ?? '',
    );
  }
}

const List<String> kArrivalSlots = ['09:30 AM', '02:00 PM', '06:00 PM'];

const List<String> kLiveAreas = [
  'Nyay Nagar',
  'Vijay Nagar',
  'Palasia',
  'Bhawarkua',
  'Scheme 78',
  'Sudama Nagar',
  'Bengali Square',
  'MR 10',
  'Rau',
];

const List<ServiceModel> kCatalogue = [
  ServiceModel(
    id: 'helper',
    title: 'Daily Helper',
    category: 'General',
    badgeText: 'GENERAL SERVICE',
    headline: 'One visit. Everything handled.',
    description:
        'Local helpers for loading, unpacking, shifting & daily site support.',
    price1Day: 450,
    price2Days: 720,
    price3Days: 1050,
    strike1Day: 600,
    imageAsset: 'assets/images/helper.png',
    fallbackIcon: Icons.support_agent_rounded,
  ),
  ServiceModel(
    id: 'mason',
    title: 'Mason Mistri',
    category: 'Civil & Finish',
    badgeText: 'CIVIL & FINISH',
    headline: 'Solid brickwork & clean plaster.',
    description: 'Skilled mistri for wall repair, plaster, waterproofing & civil finishing.',
    price1Day: 650,
    price2Days: 1120,
    price3Days: 1620,
    strike1Day: 850,
    imageAsset: 'assets/images/mason.png',
    fallbackIcon: Icons.construction_rounded,
  ),
  ServiceModel(
    id: 'electrician',
    title: 'Electrician',
    category: 'Technical',
    badgeText: 'TECHNICAL SERVICE',
    headline: 'Safe wiring & switchboard fix.',
    description:
        'MCBs, switches, fans, lights & quick electrical fault repairs.',
    price1Day: 550,
    price2Days: 950,
    price3Days: 1380,
    strike1Day: 750,
    imageAsset: 'assets/images/electrician.png',
    fallbackIcon: Icons.bolt_rounded,
  ),
  ServiceModel(
    id: 'plumber',
    title: 'Plumber Fix',
    category: 'Technical',
    badgeText: 'TECHNICAL SERVICE',
    headline: 'Zero leaks. Clean fittings.',
    description: 'Taps, mixers, concealed lines, washbasins & drainage fixes.',
    price1Day: 500,
    price2Days: 860,
    price3Days: 1240,
    strike1Day: 700,
    imageAsset: 'assets/images/plumber.png',
    fallbackIcon: Icons.plumbing_rounded,
  ),
  ServiceModel(
    id: 'carpenter',
    title: 'Carpenter',
    category: 'Civil & Finish',
    badgeText: 'CIVIL & FINISH',
    headline: 'Sharp alignment & smooth hinges.',
    description: 'Doors, locks, drawers, channels & woodwork adjustments.',
    price1Day: 700,
    price2Days: 1220,
    price3Days: 1750,
    strike1Day: 900,
    imageAsset: 'assets/images/carpenter.png',
    fallbackIcon: Icons.carpenter_rounded,
  ),
  ServiceModel(
    id: 'painter',
    title: 'Wall Painter',
    category: 'Civil & Finish',
    badgeText: 'CIVIL & FINISH',
    headline: 'Smooth coats & crisp edges.',
    description: 'Putty patch-up, primer, interior & touch-up painting.',
    price1Day: 520,
    price2Days: 900,
    price3Days: 1300,
    strike1Day: 720,
    imageAsset: 'assets/images/painter.png',
    fallbackIcon: Icons.format_paint_rounded,
  ),
  ServiceModel(
    id: 'tiles',
    title: 'Tile & Marble',
    category: 'Civil & Finish',
    badgeText: 'CIVIL & FINISH',
    headline: 'Level tiles & clean grouting.',
    description: 'Flooring repair, skirting, bathroom & kitchen tile work.',
    price1Day: 750,
    price2Days: 1300,
    price3Days: 1880,
    strike1Day: 980,
    imageAsset: 'assets/images/tiles.png',
    fallbackIcon: Icons.grid_view_rounded,
  ),
  ServiceModel(
    id: 'shifting',
    title: 'Shifting Help',
    category: 'General',
    badgeText: 'GENERAL SERVICE',
    headline: 'Careful lifting & room shifting.',
    description:
        'Boxes, appliances, furniture shifting & local room arrangement.',
    price1Day: 480,
    price2Days: 830,
    price3Days: 1190,
    strike1Day: 650,
    imageAsset: 'assets/images/shifting.png',
    fallbackIcon: Icons.local_shipping_rounded,
  ),
  ServiceModel(
    id: 'cleanup',
    title: 'Site Cleanup',
    category: 'General',
    badgeText: 'GENERAL SERVICE',
    headline: 'Clean handover after work.',
    description: 'Debris clearing, sweeping, mopping & dust-free finish.',
    price1Day: 420,
    price2Days: 720,
    price3Days: 1030,
    strike1Day: 600,
    imageAsset: 'assets/images/cleanup.png',
    fallbackIcon: Icons.cleaning_services_rounded,
  ),
];

class LabourMitraMainShell extends StatefulWidget {
  const LabourMitraMainShell({super.key});

  @override
  State<LabourMitraMainShell> createState() => _LabourMitraMainShellState();
}

class _LabourMitraMainShellState extends State<LabourMitraMainShell> {
  int _currentTab = 0;
  String _selectedArea = 'Nyay Nagar';
  String _fullAddress = AppState.selectedAddress.value;
  String _selectedCategory = 'All';
  String _serviceSearchQuery = '';
  final Set<String> _favoriteServiceIds = {};
  bool _fetchingLocation = false;

  final List<BookingModel> _bookings = [];

  @override
  void initState() {
    super.initState();
    _restoreBookings();
    _restoreFavoriteServices();
  }

  Future<void> _restoreFavoriteServices() async {
    try {
      final preferences = await SharedPreferences.getInstance();
      final saved = preferences.getStringList('favorite_service_ids') ?? [];
      final serviceIds = kCatalogue.map((service) => service.id).toSet();
      if (!mounted) return;
      setState(() {
        _favoriteServiceIds.addAll(
          saved.where((serviceId) => serviceIds.contains(serviceId)),
        );
      });
    } catch (error) {
      AppState.persistenceError.value =
          'Could not restore saved services: $error';
      _showStorageMessage(
        'Saved favourites could not be restored. Your services are still available.',
      );
    }
  }

  Future<void> _toggleFavoriteService(ServiceModel service) async {
    setState(() {
      if (!_favoriteServiceIds.add(service.id)) {
        _favoriteServiceIds.remove(service.id);
      }
    });
    try {
      final preferences = await SharedPreferences.getInstance();
      await preferences.setStringList(
        'favorite_service_ids',
        _favoriteServiceIds.toList(),
      );
    } catch (_) {
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: AppText(
            'Favourite saved for this session only; device storage failed.',
          ),
        ),
      );
    }
  }

  Future<void> _rebookService(BookingModel booking) async {
    final selection = await Navigator.of(context).push<BookingSelection>(
      MaterialPageRoute(
        builder: (_) => _ServiceDetailView(
          service: booking.service,
          address: booking.address,
          initialSiteNote: booking.siteNote,
        ),
      ),
    );
    if (selection != null) {
      await _createBooking(
        booking.service,
        selection,
        address: booking.address,
      );
    }
  }

  Future<void> _cancelBooking(BookingModel booking) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const AppText('Cancel booking?'),
        content: const AppText(
          'This marks the saved booking as cancelled on this device only. It will not notify a service provider.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, false),
            child: const AppText('Keep booking'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(dialogContext, true),
            style: TextButton.styleFrom(foregroundColor: Colors.red.shade700),
            child: const AppText('Yes, cancel booking'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    await _saveBookingUpdate(
      booking,
      booking.copyWith(status: 'Cancelled locally • demo'),
      'Booking cancelled on this device.',
    );
  }

  Future<void> _rescheduleBooking(BookingModel booking) async {
    final today = DateUtils.dateOnly(DateTime.now());
    final newDate = await showDatePicker(
      context: context,
      initialDate: booking.requestedDate.isBefore(today)
          ? today
          : booking.requestedDate,
      firstDate: today,
      lastDate: DateTime(2100, 12, 31),
      helpText: 'Select a new arrival date',
    );
    if (newDate == null || !mounted) return;

    final newSlot = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: kRoyalIvory,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (sheetContext) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 12),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const AppText(
                'Choose a new arrival slot',
                style: TextStyle(
                  color: kRoyalNavy,
                  fontSize: 17,
                  fontWeight: FontWeight.w800,
                ),
              ),
              const SizedBox(height: 8),
              ...kArrivalSlots.map(
                (slot) => ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: AppText(slot),
                  trailing: slot == booking.slot
                      ? const Icon(Icons.check_circle, color: kRoyalGold)
                      : null,
                  onTap: () => Navigator.pop(sheetContext, slot),
                ),
              ),
            ],
          ),
        ),
      ),
    );
    if (newSlot == null || !mounted) return;

    await _saveBookingUpdate(
      booking,
      booking.copyWith(
        requestedDate: DateUtils.dateOnly(newDate),
        slot: newSlot,
        status: 'Rescheduled locally • demo',
      ),
      'Booking rescheduled on this device.',
    );
  }

  Future<void> _saveBookingUpdate(
    BookingModel original,
    BookingModel updated,
    String successMessage,
  ) async {
    final index = _bookings.indexWhere(
      (booking) => booking.bookingId == original.bookingId,
    );
    if (index == -1) return;

    setState(() => _bookings[index] = updated);
    AppState.upcomingBookings.value = AppState.upcomingBookings.value.map((
      record,
    ) {
      if (record is Map<String, dynamic> &&
          record['bookingId'] == updated.bookingId) {
        return {
          ...record,
          'date':
              '${MaterialLocalizations.of(context).formatMediumDate(updated.requestedDate)} • ${updated.slot}',
          'status': updated.status,
        };
      }
      return record;
    }).toList();
    try {
      await _persistBookings();
    } catch (error) {
      AppState.persistenceError.value = 'Could not save booking update: $error';
      _showStorageMessage(
        'Update applied for this session only; local storage failed. No provider was notified.',
      );
      return;
    }
    _showStorageMessage(successMessage);
  }

  Future<void> _restoreBookings() async {
    try {
      final preferences = await SharedPreferences.getInstance();
      final saved = preferences.getString('local_booking_records');
      if (saved == null) return;
      final records = (jsonDecode(saved) as List<dynamic>)
          .map(
            (record) => BookingModel.fromJson(record as Map<String, dynamic>),
          )
          .toList();
      if (!mounted) return;
      setState(() => _bookings.addAll(records));
    } catch (error) {
      AppState.persistenceError.value =
          'Could not restore local bookings: $error';
      _showStorageMessage(
        'Saved bookings could not be restored. Some requests may be missing.',
      );
    }
  }

  void _showStorageMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: AppText(message)));
  }

  Future<void> _persistBookings() async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(
      'local_booking_records',
      jsonEncode(_bookings.map((booking) => booking.toJson()).toList()),
    );
  }

  Future<String?> _detectCurrentAddress() async {
    final serviceEnabled = await Geolocator.isLocationServiceEnabled();
    if (!serviceEnabled) {
      throw Exception('Location service (GPS) is turned off.');
    }

    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      throw Exception('Location permission denied.');
    }

    final pos = await Geolocator.getCurrentPosition(
      locationSettings: const LocationSettings(accuracy: LocationAccuracy.high),
    );

    return 'GPS Pin (${pos.latitude.toStringAsFixed(4)}, ${pos.longitude.toStringAsFixed(4)}) • $_selectedArea, Indore';
  }

  Future<void> _callPolice112() async {
    final uri = Uri(scheme: 'tel', path: '112');
    try {
      final launched = await launchUrl(
        uri,
        mode: LaunchMode.externalApplication,
      );
      if (!launched && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            behavior: SnackBarBehavior.floating,
            backgroundColor: kRoyalNavy,
            content: const AppText(
              'Could not open the dialer. Please dial 112 manually.',
            ),
          ),
        );
      }
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            behavior: SnackBarBehavior.floating,
            backgroundColor: kRoyalNavy,
            content: AppText(
              'Could not open the dialer. Please dial 112 manually.',
            ),
          ),
        );
      }
    }
  }

  Future<void> _prepareAdminSosMessage(BookingModel booking) async {
    final message = [
      'Emergency assistance requested.',
      'Booking: ${booking.bookingId}',
      'Service: ${booking.service.title}',
      'Address: ${booking.address}',
      'Requested date: ${MaterialLocalizations.of(context).formatMediumDate(booking.requestedDate)} at ${booking.slot}',
    ].join('\n');
    final uri = Uri(scheme: 'sms', queryParameters: {'body': message});
    try {
      final launched = await launchUrl(
        uri,
        mode: LaunchMode.externalApplication,
      );
      if (!launched && mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: AppText(
              'SMS could not be opened. You can still call 112.',
            ),
          ),
        );
      }
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: AppText(
              'SMS could not be opened. You can still call 112.',
            ),
          ),
        );
      }
    }
  }

  void _openLocationSheet() {
    final ctrl = TextEditingController(text: _fullAddress);
    String? statusNote;

    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.white,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(26)),
      ),
      builder: (ctx) {
        return StatefulBuilder(
          builder: (ctx, setSheetState) {
            return Padding(
              padding: EdgeInsets.fromLTRB(
                18,
                16,
                18,
                MediaQuery.of(ctx).viewInsets.bottom + 22,
              ),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Center(
                    child: Container(
                      width: 42,
                      height: 4,
                      decoration: BoxDecoration(
                        color: kRoyalGold,
                        borderRadius: BorderRadius.circular(10),
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                  const Row(
                    children: [
                      Icon(
                        Icons.workspace_premium_rounded,
                        color: kRoyalGold,
                        size: 22,
                      ),
                      SizedBox(width: 8),
                      AppText(
                        'Choose service location',
                        style: TextStyle(
                          fontSize: 19,
                          fontWeight: FontWeight.w800,
                          color: kRoyalNavy,
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  SizedBox(
                    width: double.infinity,
                    child: OutlinedButton.icon(
                      style: OutlinedButton.styleFrom(
                        foregroundColor: kRoyalNavy,
                        backgroundColor: kRoyalGoldSoft,
                        side: const BorderSide(color: kRoyalGold, width: 1.2),
                        padding: const EdgeInsets.symmetric(vertical: 13),
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                      onPressed: _fetchingLocation
                          ? null
                          : () async {
                              setState(() => _fetchingLocation = true);
                              setSheetState(
                                () => statusNote =
                                    'Fetching high-accuracy GPS pin...',
                              );
                              try {
                                final detected = await _detectCurrentAddress();
                                if (detected != null && detected.isNotEmpty) {
                                  ctrl.text = detected;
                                  setState(() {
                                    _fullAddress = detected;
                                    AppState.selectedAddress.value = detected;
                                  });
                                  setSheetState(
                                    () =>
                                        statusNote = 'Live GPS location locked',
                                  );
                                }
                              } catch (e) {
                                setSheetState(
                                  () => statusNote = e.toString().replaceFirst(
                                    'Exception: ',
                                    '',
                                  ),
                                );
                              } finally {
                                if (mounted) {
                                  setState(() => _fetchingLocation = false);
                                }
                              }
                            },
                      icon: _fetchingLocation
                          ? const SizedBox(
                              width: 16,
                              height: 16,
                              child: CircularProgressIndicator(
                                strokeWidth: 2,
                                color: kRoyalGold,
                              ),
                            )
                          : const Icon(Icons.my_location_rounded, size: 19),
                      label: const AppText(
                        'Use Current Location (Auto Fetch)',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ),
                  if (statusNote != null) ...[
                    const SizedBox(height: 8),
                    AppText(
                      statusNote!,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w700,
                        color: kRoyalGold,
                      ),
                    ),
                  ],
                  const SizedBox(height: 14),
                  const AppText(
                    'Or enter address manually',
                    style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF4B5563),
                    ),
                  ),
                  const SizedBox(height: 6),
                  TextField(
                    controller: ctrl,
                    maxLines: 2,
                    decoration: InputDecoration(
                      hintText: AppTranslations.translate(
                        'House / plot / colony / city',
                        AppLanguageController.locale.value,
                      ),
                      filled: true,
                      fillColor: kRoyalIvory,
                      enabledBorder: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(14),
                        borderSide: const BorderSide(color: kRoyalBorder),
                      ),
                      focusedBorder: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(14),
                        borderSide: const BorderSide(
                          color: kRoyalGold,
                          width: 1.5,
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(height: 14),
                  SizedBox(
                    width: double.infinity,
                    height: 48,
                    child: FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: kRoyalNavy,
                        foregroundColor: Colors.white,
                        shape: RoundedRectangleBorder(
                          borderRadius: BorderRadius.circular(14),
                        ),
                      ),
                      onPressed: () {
                        final v = ctrl.text.trim();
                        if (v.isEmpty) {
                          setSheetState(
                            () =>
                                statusNote = 'Please enter a service address.',
                          );
                          return;
                        }
                        setState(() {
                          _fullAddress = v;
                          AppState.selectedAddress.value = v;
                        });
                        Navigator.pop(ctx);
                      },
                      child: const AppText(
                        'Confirm Location',
                        style: TextStyle(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ),
                ],
              ),
            );
          },
        );
      },
    ).whenComplete(ctrl.dispose);
  }

  void _showEmergencyOptions(BookingModel booking) {
    showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
        title: const Row(
          children: [
            Icon(Icons.warning_amber_rounded, color: Color(0xFFDC2626)),
            SizedBox(width: 8),
            AppText('Emergency SOS', style: TextStyle(color: kRoyalNavy)),
          ],
        ),
        content: const AppText(
          'No admin contact is configured. This opens a text message so you can choose the official admin contact and send it yourself. For immediate danger, call 112.',
        ),
        actions: [
          TextButton(
            onPressed: () {
              Navigator.pop(ctx);
              _prepareAdminSosMessage(booking);
            },
            child: const AppText(
              'Alert admin',
              style: TextStyle(color: kRoyalNavy),
            ),
          ),
          FilledButton.icon(
            style: FilledButton.styleFrom(
              backgroundColor: const Color(0xFFDC2626),
            ),
            onPressed: () async {
              Navigator.pop(ctx);
              await _callPolice112();
            },
            icon: const Icon(Icons.call_rounded, size: 18),
            label: const AppText('Call 112'),
          ),
        ],
      ),
    );
  }

  Future<void> _createBooking(
    ServiceModel service,
    BookingSelection selection, {
    String? address,
  }) async {
    final requestAddress = address ?? _fullAddress;
    int bookingId;
    String status;
    try {
      bookingId = await LabourMitraApi.instance.createBooking(
        category: service.category,
        serviceType: service.title,
        bookingDate:
            selection.requestedDate.toIso8601String().split('T').first,
        area: requestAddress,
        bookingType: selection.days == 1 ? 'full_day' : 'hourly',
        selectedHours: selection.days == 1 ? null : selection.days * 8,
      );
      status = 'Request sent to LabourMitra';
    } on ApiException {
      bookingId = 0;
      status = 'Request saved on this device (demo)';
    }
    if (!mounted) return;
    setState(() {
      _bookings.insert(
        0,
        BookingModel(
          bookingId: bookingId,
          service: service,
          days: selection.days,
          totalAmount: selection.totalAmount,
          requestedDate: selection.requestedDate,
          slot: selection.slot,
          address: requestAddress,
          status: status,
          shiftType: selection.shiftType,
          addons: List.unmodifiable(selection.addons),
          siteNote: selection.siteNote,
        ),
      );
      _currentTab = 1;
    });
    AppState.upcomingBookings.value = [
      {
        'bookingId': bookingId,
        'title': service.title,
        'date':
            '${MaterialLocalizations.of(context).formatMediumDate(selection.requestedDate)} • ${selection.slot}',
        'status': status,
        'price': '₹${selection.totalAmount}',
      },
      ...AppState.upcomingBookings.value,
    ];
    var persisted = true;
    try {
      await _persistBookings();
    } catch (error) {
      persisted = false;
      AppState.persistenceError.value = 'Could not save booking: $error';
    }
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(
        behavior: SnackBarBehavior.floating,
        backgroundColor: kRoyalNavy,
        content: AppText(
          persisted
              ? 'Request saved on this device: ${service.title} • ₹${selection.totalAmount}. It was not sent to a provider.'
              : 'Request saved for this session only. Local storage failed, and no provider was contacted.',
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final query = _serviceSearchQuery.trim().toLowerCase();
    final filtered = kCatalogue.where((item) {
      final matchesCategory =
          _selectedCategory == 'All' ||
          (_selectedCategory == 'Favourites'
              ? _favoriteServiceIds.contains(item.id)
              : item.category == _selectedCategory);
      final matchesQuery =
          query.isEmpty ||
          '${item.title} ${item.category} ${item.description} ${item.badgeText}'
              .toLowerCase()
              .contains(query) ||
          '${AppTranslations.translate(item.title, AppLanguageController.locale.value)} '
                  '${AppTranslations.translate(item.category, AppLanguageController.locale.value)} '
                  '${AppTranslations.translate(item.description, AppLanguageController.locale.value)} '
                  '${AppTranslations.translate(item.badgeText, AppLanguageController.locale.value)}'
              .toLowerCase()
              .contains(query);
      return matchesCategory && matchesQuery;
    }).toList();

    final pages = [
      _SnabbitHomeView(
        selectedArea: _selectedArea,
        fullAddress: _fullAddress,
        selectedCategory: _selectedCategory,
        searchQuery: _serviceSearchQuery,
        favoriteServiceIds: _favoriteServiceIds,
        services: filtered,
        onOpenProfile: () => setState(() => _currentTab = 2),
        onAreaSelected: (area) {
          setState(() {
            _selectedArea = area;
            _fullAddress = '7, Vaibhav Lakshmi Nagar, $area, Indore';
            AppState.selectedAddress.value = _fullAddress;
          });
        },
        onEditLocation: _openLocationSheet,
        onCategorySelected: (cat) => setState(() => _selectedCategory = cat),
        onSearchChanged: (value) => setState(() => _serviceSearchQuery = value),
        onFavoriteToggle: _toggleFavoriteService,
        onOpenService: (service) async {
          final picked = await Navigator.of(context).push<BookingSelection>(
            MaterialPageRoute(
              builder: (_) =>
                  _ServiceDetailView(service: service, address: _fullAddress),
            ),
          );
          if (picked != null) {
            await _createBooking(service, picked);
          }
        },
      ),
      _SnabbitBookingsView(
        bookings: _bookings,
        backendBookings: const _BackendBookingsPanel(showAccountActions: false),
        onGoHome: () => setState(() => _currentTab = 0),
        onSosTap: _showEmergencyOptions,
        onRebook: _rebookService,
        onCancel: _cancelBooking,
        onReschedule: _rescheduleBooking,
      ),
      ProfileScreen(
        bookingCount: _bookings.length,
        onOpenBookings: () => setState(() => _currentTab = 1),
        accountSection: const _BackendBookingsPanel(showBookingList: false),
        onAddressSelected: (address) => setState(() {
          _fullAddress = address;
        }),
      ),
    ];

    return PopScope(
      canPop: _currentTab == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _currentTab != 0) {
          setState(() => _currentTab = 0);
        }
      },
      child: Scaffold(
        extendBody: true,
        backgroundColor: kRoyalIvory,
        body: pages[_currentTab],
        bottomNavigationBar: SafeArea(
          minimum: const EdgeInsets.fromLTRB(20, 0, 20, 14),
          child: Container(
            height: 68,
            padding: const EdgeInsets.all(5),
            decoration: BoxDecoration(
              color: kRoyalNavy,
              borderRadius: BorderRadius.circular(36),
              border: Border.all(color: kRoyalGold.withValues(alpha: 0.45)),
              boxShadow: const [
                BoxShadow(
                  color: Color(0x280B132B),
                  blurRadius: 22,
                  offset: Offset(0, 10),
                ),
              ],
            ),
            child: Row(
              children: [
                _FloatingNavItem(
                  label: 'Home',
                  icon: Icons.home_outlined,
                  activeIcon: Icons.home_rounded,
                  selected: _currentTab == 0,
                  onTap: () => setState(() => _currentTab = 0),
                ),
                _FloatingNavItem(
                  label: 'My Bookings',
                  icon: Icons.calendar_today_outlined,
                  activeIcon: Icons.event_available_rounded,
                  selected: _currentTab == 1,
                  onTap: () => setState(() => _currentTab = 1),
                ),
                _FloatingNavItem(
                  label: 'Profile',
                  icon: Icons.person_outline_rounded,
                  activeIcon: Icons.person_rounded,
                  selected: _currentTab == 2,
                  onTap: () => setState(() => _currentTab = 2),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _FloatingNavItem extends StatelessWidget {
  final String label;
  final IconData icon;
  final IconData activeIcon;
  final bool selected;
  final VoidCallback onTap;

  const _FloatingNavItem({
    required this.label,
    required this.icon,
    required this.activeIcon,
    required this.selected,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(30),
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          decoration: BoxDecoration(
            color: selected ? kRoyalGoldSoft : Colors.transparent,
            borderRadius: BorderRadius.circular(30),
            border: selected
                ? Border.all(color: kRoyalGold.withValues(alpha: 0.55))
                : null,
          ),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              Icon(
                selected ? activeIcon : icon,
                size: 20,
                color: selected ? kRoyalNavy : const Color(0xFFD1D5DB),
              ),
              const SizedBox(height: 2),
              AppText(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w800,
                  color: selected ? kRoyalNavy : const Color(0xFFD1D5DB),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SnabbitHomeView extends StatelessWidget {
  final String selectedArea;
  final String fullAddress;
  final String selectedCategory;
  final String searchQuery;
  final Set<String> favoriteServiceIds;
  final List<ServiceModel> services;
  final ValueChanged<String> onAreaSelected;
  final VoidCallback onEditLocation;
  final VoidCallback onOpenProfile;
  final ValueChanged<String> onCategorySelected;
  final ValueChanged<String> onSearchChanged;
  final ValueChanged<ServiceModel> onFavoriteToggle;
  final ValueChanged<ServiceModel> onOpenService;

  const _SnabbitHomeView({
    required this.selectedArea,
    required this.fullAddress,
    required this.selectedCategory,
    required this.searchQuery,
    required this.favoriteServiceIds,
    required this.services,
    required this.onAreaSelected,
    required this.onEditLocation,
    required this.onOpenProfile,
    required this.onCategorySelected,
    required this.onSearchChanged,
    required this.onFavoriteToggle,
    required this.onOpenService,
  });

  @override
  Widget build(BuildContext context) {
    const categories = [
      'All',
      'Favourites',
      'General',
      'Civil & Finish',
      'Technical',
    ];

    return CustomScrollView(
      physics: const BouncingScrollPhysics(),
      slivers: [
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(18, 48, 18, 10),
            child: Row(
              children: [
                Expanded(
                  child: InkWell(
                    onTap: onEditLocation,
                    borderRadius: BorderRadius.circular(14),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              Icons.location_on_rounded,
                              size: 20,
                              color: kRoyalGold,
                            ),
                            SizedBox(width: 4),
                            AppText(
                              'Location',
                              style: TextStyle(
                                fontSize: 20,
                                fontWeight: FontWeight.w800,
                                color: kRoyalNavy,
                              ),
                            ),
                            Icon(
                              Icons.arrow_drop_down_rounded,
                              size: 26,
                              color: kRoyalNavy,
                            ),
                          ],
                        ),
                        AppText(
                          fullAddress,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            fontSize: 12.5,
                            color: Color(0xFF6B7280),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
                IconButton(
                  tooltip: AppTranslations.translate(
                    'Open profile',
                    AppLanguageController.locale.value,
                  ),
                  onPressed: onOpenProfile,
                  style: IconButton.styleFrom(
                    backgroundColor: kRoyalGoldSoft,
                    foregroundColor: kRoyalNavy,
                    side: const BorderSide(color: kRoyalBorder),
                  ),
                  icon: const Icon(Icons.person_outline_rounded),
                ),
              ],
            ),
          ),
        ),
        const SliverToBoxAdapter(
          child: Padding(
            padding: EdgeInsets.fromLTRB(18, 12, 18, 10),
            child: AppText(
              'Service areas',
              style: TextStyle(
                fontSize: 19,
                fontWeight: FontWeight.w800,
                color: kRoyalNavy,
              ),
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: SizedBox(
            height: 42,
            child: ListView.separated(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              scrollDirection: Axis.horizontal,
              itemCount: kLiveAreas.length,
              separatorBuilder: (_, __) => const SizedBox(width: 8),
              itemBuilder: (context, idx) {
                final area = kLiveAreas[idx];
                final active = area == selectedArea;
                return ChoiceChip(
                  label: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (active) ...[
                        const Icon(
                          Icons.check_rounded,
                          size: 14,
                          color: kRoyalGoldSoft,
                        ),
                        const SizedBox(width: 4),
                      ],
                      AppText(area),
                    ],
                  ),
                  selected: active,
                  showCheckmark: false,
                  selectedColor: kRoyalNavy,
                  backgroundColor: Colors.white,
                  labelStyle: TextStyle(
                    fontSize: 12.5,
                    fontWeight: FontWeight.w700,
                    color: active ? kRoyalGoldSoft : kRoyalNavy,
                  ),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                    side: BorderSide(
                      color: active ? kRoyalGold : kRoyalBorder,
                      width: active ? 1.3 : 1,
                    ),
                  ),
                  onSelected: (selected) {
                    if (selected) onAreaSelected(area);
                  },
                );
              },
            ),
          ),
        ),
        const SliverToBoxAdapter(
          child: Padding(
            padding: EdgeInsets.fromLTRB(18, 22, 18, 10),
            child: AppText(
              'One Expert who can do it all',
              style: TextStyle(
                fontSize: 19,
                fontWeight: FontWeight.w800,
                color: kRoyalNavy,
              ),
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: SizedBox(
            height: 42,
            child: ListView.separated(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              scrollDirection: Axis.horizontal,
              itemCount: categories.length,
              separatorBuilder: (_, __) => const SizedBox(width: 8),
              itemBuilder: (context, idx) {
                final cat = categories[idx];
                final active = cat == selectedCategory;
                return FilterChip(
                  label: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (active) ...[
                        const Icon(
                          Icons.check_rounded,
                          size: 14,
                          color: kRoyalGoldSoft,
                        ),
                        const SizedBox(width: 4),
                      ],
                      AppText(cat),
                    ],
                  ),
                  selected: active,
                  showCheckmark: false,
                  selectedColor: kRoyalNavy,
                  backgroundColor: Colors.white,
                  labelStyle: TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w800,
                    color: active ? kRoyalGoldSoft : const Color(0xFF374151),
                  ),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(999),
                    side: BorderSide(color: active ? kRoyalGold : kRoyalBorder),
                  ),
                  onSelected: (selected) {
                    if (selected) onCategorySelected(cat);
                  },
                );
              },
            ),
          ),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 14)),
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: TextField(
              onChanged: onSearchChanged,
              decoration: InputDecoration(
                hintText: AppTranslations.translate(
                  'Search services',
                  AppLanguageController.locale.value,
                ),
                prefixIcon: const Icon(Icons.search_rounded),
                filled: true,
                fillColor: Colors.white,
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(14),
                  borderSide: const BorderSide(color: kRoyalBorder),
                ),
                enabledBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(14),
                  borderSide: const BorderSide(color: kRoyalBorder),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(14),
                  borderSide: const BorderSide(color: kRoyalGold, width: 1.5),
                ),
              ),
            ),
          ),
        ),
        const SliverToBoxAdapter(child: SizedBox(height: 12)),
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: AnimatedSize(
              duration: const Duration(milliseconds: 220),
              curve: Curves.easeInOut,
              alignment: Alignment.topCenter,
              child: services.isEmpty
                  ? Padding(
                      padding: const EdgeInsets.symmetric(vertical: 28),
                      child: Column(
                        children: [
                          const Icon(
                            Icons.search_off_rounded,
                            color: kRoyalNavy,
                            size: 34,
                          ),
                          const SizedBox(height: 8),
                          const AppText(
                            'No services match your search',
                            style: TextStyle(
                              color: kRoyalNavy,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          const SizedBox(height: 4),
                          AppText(
                            searchQuery.isEmpty
                                ? 'Choose another category to view services.'
                                : 'Try a different service name or category.',
                            textAlign: TextAlign.center,
                            style: const TextStyle(
                              color: Color(0xFF6B7280),
                              fontSize: 12,
                            ),
                          ),
                        ],
                      ),
                    )
                  : GridView.builder(
                      key: ValueKey(
                        services.map((service) => service.id).join(','),
                      ),
                      primary: false,
                      shrinkWrap: true,
                      physics: const NeverScrollableScrollPhysics(),
                      gridDelegate:
                          const SliverGridDelegateWithFixedCrossAxisCount(
                            crossAxisCount: 3,
                            mainAxisSpacing: 14,
                            crossAxisSpacing: 12,
                            childAspectRatio: 0.72,
                          ),
                      itemCount: services.length,
                      itemBuilder: (context, index) {
                        final item = services[index];
                        return TweenAnimationBuilder<double>(
                          tween: Tween(begin: 0.88, end: 1),
                          duration: Duration(milliseconds: 180 + (index * 25)),
                          curve: Curves.easeOutCubic,
                          builder: (context, value, child) => Opacity(
                            opacity: value,
                            child: Transform.translate(
                              offset: Offset(0, (1 - value) * 12),
                              child: child,
                            ),
                          ),
                          child: _ServiceTileCard(
                            item: item,
                            isFavorite: favoriteServiceIds.contains(item.id),
                            onFavoriteToggle: () => onFavoriteToggle(item),
                            onTap: () => onOpenService(item),
                          ),
                        );
                      },
                    ),
            ),
          ),
        ),
        SliverToBoxAdapter(
          child: Padding(
            padding: const EdgeInsets.fromLTRB(16, 26, 16, 10),
            child: Container(
              height: MediaQuery.sizeOf(context).width < 390 ? 280 : 232,
              padding: const EdgeInsets.all(14),
              clipBehavior: Clip.antiAlias,
              decoration: BoxDecoration(
                borderRadius: BorderRadius.circular(24),
                color: kRoyalNavy,
                border: Border.all(color: kRoyalGold, width: 1.2),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x220B132B),
                    blurRadius: 18,
                    offset: Offset(0, 8),
                  ),
                ],
              ),
              child: LayoutBuilder(
                builder: (context, constraints) {
                  final imageWidth = constraints.maxWidth < 280 ? 72.0 : 82.0;
                  return Row(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Expanded(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(4, 4, 12, 4),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisAlignment: MainAxisAlignment.spaceBetween,
                            children: [
                              Container(
                                padding: const EdgeInsets.symmetric(
                                  horizontal: 10,
                                  vertical: 6,
                                ),
                                decoration: BoxDecoration(
                                  color: kRoyalGold,
                                  borderRadius: BorderRadius.circular(999),
                                ),
                                child: const AppText(
                                  'MADE FOR LOCAL HOME SERVICES',
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: TextStyle(
                                    color: kRoyalNavy,
                                    fontSize: 9,
                                    fontWeight: FontWeight.w900,
                                    letterSpacing: 0.2,
                                  ),
                                ),
                              ),
                              const Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  AppText(
                                    'A clearer way to plan home services',
                                    style: TextStyle(
                                      fontSize: 20,
                                      height: 1.1,
                                      fontWeight: FontWeight.w800,
                                      color: Colors.white,
                                    ),
                                  ),
                                  SizedBox(height: 8),
                                  AppText(
                                    'Choose a service, set a date and review your estimate.',
                                    style: TextStyle(
                                      fontSize: 12,
                                      height: 1.35,
                                      color: Color(0xFFD8DCE7),
                                    ),
                                  ),
                                ],
                              ),
                              Row(
                                children: [
                                  const Icon(
                                    Icons.check_circle_rounded,
                                    color: kRoyalGold,
                                    size: 17,
                                  ),
                                  const SizedBox(width: 6),
                                  const Expanded(
                                    child: AppText(
                                      'Clear choices. No surprises.',
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: TextStyle(
                                        color: Colors.white,
                                        fontSize: 11,
                                        fontWeight: FontWeight.w700,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),
                      ),
                      ClipRRect(
                        borderRadius: BorderRadius.circular(18),
                        child: SizedBox(
                          width: imageWidth,
                          height: double.infinity,
                          child: Image.asset(
                            'assets/images/helper.png',
                            fit: BoxFit.cover,
                            errorBuilder: (_, __, ___) => const ColoredBox(
                              color: Color(0xFF263453),
                              child: Icon(
                                Icons.home_repair_service_rounded,
                                color: kRoyalGold,
                                size: 46,
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ),
        SliverToBoxAdapter(child: const _EditorialBottomBanner()),
        const SliverToBoxAdapter(child: SizedBox(height: 92)),
      ],
    );
  }
}

class _ServiceTileCard extends StatelessWidget {
  final ServiceModel item;
  final bool isFavorite;
  final VoidCallback onFavoriteToggle;
  final VoidCallback onTap;

  const _ServiceTileCard({
    required this.item,
    required this.isFavorite,
    required this.onFavoriteToggle,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Container(
              width: double.infinity,
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(18),
                border: Border.all(color: kRoyalBorder),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x0A0B132B),
                    blurRadius: 10,
                    offset: Offset(0, 4),
                  ),
                ],
              ),
              clipBehavior: Clip.antiAlias,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Image.asset(
                    item.imageAsset,
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => Center(
                      child: Icon(
                        item.fallbackIcon,
                        size: 34,
                        color: kRoyalNavy,
                      ),
                    ),
                  ),
                  Positioned(
                    top: 4,
                    right: 4,
                    child: IconButton(
                      tooltip: AppTranslations.translate(
                        isFavorite ? 'Remove favourite' : 'Add favourite',
                        AppLanguageController.locale.value,
                      ),
                      onPressed: onFavoriteToggle,
                      style: IconButton.styleFrom(
                        backgroundColor: Colors.white.withValues(alpha: 0.94),
                        foregroundColor: kRoyalNavy,
                        minimumSize: const Size(34, 34),
                        padding: const EdgeInsets.all(6),
                      ),
                      icon: Icon(
                        isFavorite
                            ? Icons.favorite_rounded
                            : Icons.favorite_border_rounded,
                        size: 20,
                        color: isFavorite
                            ? const Color(0xFFB42318)
                            : kRoyalNavy,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 6),
          AppText(
            item.title,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: const TextStyle(
              fontSize: 12.5,
              fontWeight: FontWeight.w700,
              color: kRoyalNavy,
            ),
          ),
          const SizedBox(height: 1),
          AppText(
            '₹${item.price1Day}/day',
            style: const TextStyle(
              fontSize: 11.5,
              fontWeight: FontWeight.w800,
              color: kRoyalGold,
            ),
          ),
        ],
      ),
    );
  }
}

class _EditorialBottomBanner extends StatelessWidget {
  const _EditorialBottomBanner();

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
      child: Container(
        decoration: BoxDecoration(
          color: kRoyalNavy,
          borderRadius: BorderRadius.circular(24),
          border: Border.all(color: kRoyalGold, width: 1.2),
          boxShadow: const [
            BoxShadow(
              color: Color(0x1A0B132B),
              blurRadius: 16,
              offset: Offset(0, 6),
            ),
          ],
        ),
        clipBehavior: Clip.antiAlias,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            AspectRatio(
              aspectRatio: 0.75,
              child: Stack(
                fit: StackFit.expand,
                children: [
                  Image.asset(
                    'assets/images/urban_banner.png',
                    fit: BoxFit.cover,
                    errorBuilder: (_, __, ___) => const ColoredBox(
                      color: Color(0xFF263453),
                      child: Icon(
                        Icons.cottage_rounded,
                        color: kRoyalGold,
                        size: 68,
                      ),
                    ),
                  ),
                  const DecoratedBox(
                    decoration: BoxDecoration(
                      gradient: LinearGradient(
                        begin: Alignment.topCenter,
                        end: Alignment.bottomCenter,
                        colors: [Color(0x330B132B), Colors.transparent],
                        stops: [0, 0.35],
                      ),
                    ),
                  ),
                  Positioned(
                    left: 18,
                    top: 18,
                    child: Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 7,
                      ),
                      decoration: BoxDecoration(
                        color: kRoyalNavy.withValues(alpha: 0.9),
                        borderRadius: BorderRadius.circular(999),
                        border: Border.all(color: kRoyalGold),
                      ),
                      child: const AppText(
                        'LM  LabourMitra',
                        style: TextStyle(
                          fontSize: 11.5,
                          fontWeight: FontWeight.w800,
                          color: Colors.white,
                        ),
                      ),
                    ),
                  ),
                ],
              ),
            ),
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 18, 20, 20),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const AppText(
                    'Elevating\neveryday living',
                    style: TextStyle(
                      fontSize: 30,
                      height: 1.04,
                      fontWeight: FontWeight.w900,
                      color: Colors.white,
                    ),
                  ),
                  const SizedBox(height: 9),
                  const AppText(
                    'Home and site services, planned around your day.',
                    style: TextStyle(
                      fontSize: 13,
                      height: 1.4,
                      color: Color(0xFFF2F3F6),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                  const SizedBox(height: 14),
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 11,
                      vertical: 7,
                    ),
                    decoration: BoxDecoration(
                      color: kRoyalGold,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: const AppText(
                      'Repairs  ·  Skilled trades  ·  Moving help',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(
                        color: kRoyalNavy,
                        fontSize: 10.5,
                        fontWeight: FontWeight.w800,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _ServiceDetailView extends StatefulWidget {
  final ServiceModel service;
  final String address;
  final String initialSiteNote;

  const _ServiceDetailView({
    required this.service,
    required this.address,
    this.initialSiteNote = '',
  });

  @override
  State<_ServiceDetailView> createState() => _ServiceDetailViewState();
}

class _ServiceDetailViewState extends State<_ServiceDetailView> {
  int _days = 1;
  DateTime _requestedDate = DateUtils.dateOnly(DateTime.now());
  String _slot = '09:30 AM';

  static const List<String> _slots = kArrivalSlots;

  final Set<String> _selectedAddons = {};
  String _shiftType = 'Standard Shift';
  late final TextEditingController _siteNoteController;

  static const Map<String, int> _addonRates = {
    'Priority Dispatch': 99,
    'Extra Helper': 250,
    'Site Cleanup': 120,
  };

  static const Map<String, int> _shiftExtraPerDay = {
    'Standard Shift': 0,
    'Extended Shift': 150,
    'Full-Day Crew': 300,
  };

  @override
  void initState() {
    super.initState();
    _siteNoteController = TextEditingController(text: widget.initialSiteNote);
  }

  @override
  void dispose() {
    _siteNoteController.dispose();
    super.dispose();
  }

  Future<void> _selectRequestedDate() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final selectedDate = await showDatePicker(
      context: context,
      initialDate: _requestedDate.isBefore(today) ? today : _requestedDate,
      firstDate: today,
      lastDate: DateTime(2100, 12, 31),
      helpText: AppTranslations.translate(
        'Select an arrival date',
        AppLanguageController.locale.value,
      ),
    );
    if (selectedDate != null && mounted) {
      setState(() => _requestedDate = DateUtils.dateOnly(selectedDate));
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.service;
    final total = s.priceFor(_days);
    final int addonPerDay = _selectedAddons.fold<int>(
      0,
      (sum, item) => sum + (_addonRates[item] ?? 0),
    );
    final int shiftPerDay = _shiftExtraPerDay[_shiftType] ?? 0;
    final int dailyRate = addonPerDay + shiftPerDay;
    final int grandTotal = total + (dailyRate * _days);

    return Scaffold(
      backgroundColor: kRoyalIvory,
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
          child: SizedBox(
            height: 54,
            child: FilledButton(
              style: FilledButton.styleFrom(
                backgroundColor: kRoyalNavy,
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(16),
                  side: const BorderSide(color: kRoyalGold, width: 1.1),
                ),
              ),
              onPressed: () {
                showModalBottomSheet(
                  context: context,
                  isScrollControlled: true,
                  backgroundColor: Colors.white,
                  shape: const RoundedRectangleBorder(
                    borderRadius: BorderRadius.vertical(
                      top: Radius.circular(24),
                    ),
                  ),
                  builder: (sheetContext) {
                    return SafeArea(
                      child: SingleChildScrollView(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(20, 12, 20, 20),
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Center(
                                child: Container(
                                  width: 42,
                                  height: 4,
                                  decoration: BoxDecoration(
                                    color: kRoyalGold,
                                    borderRadius: BorderRadius.circular(10),
                                  ),
                                ),
                              ),
                              const SizedBox(height: 14),
                              const AppText(
                                'Booking Summary',
                                style: TextStyle(
                                  fontSize: 19,
                                  fontWeight: FontWeight.w800,
                                  color: kRoyalNavy,
                                ),
                              ),
                              const SizedBox(height: 4),
                              const AppText(
                                'Check your service request and estimate before saving it on this device.',
                                style: TextStyle(
                                  fontSize: 12.5,
                                  color: Color(0xFF6B7280),
                                ),
                              ),
                              const SizedBox(height: 14),
                              Container(
                                width: double.infinity,
                                padding: const EdgeInsets.all(14),
                                decoration: BoxDecoration(
                                  color: kRoyalGoldSoft,
                                  borderRadius: BorderRadius.circular(16),
                                  border: Border.all(color: kRoyalBorder),
                                ),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    AppText(
                                      'Service: ${s.title}',
                                      style: const TextStyle(
                                        fontSize: 13.5,
                                        fontWeight: FontWeight.w700,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      'Provider: not assigned in this demo',
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w600,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      'Shift & Duration: $_shiftType • $_days ${_days == 1 ? 'Day' : 'Days'}',
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w500,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      'Arrival date: ${MaterialLocalizations.of(context).formatMediumDate(_requestedDate)}',
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w500,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      'Arrival Slot: $_slot',
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w500,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      'Address: ${widget.address}',
                                      style: const TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w500,
                                        color: kRoyalNavy,
                                      ),
                                    ),
                                    const Divider(
                                      height: 18,
                                      color: kRoyalBorder,
                                    ),
                                    const Row(
                                      children: [
                                        Expanded(
                                          child: AppText(
                                            'Provider verification',
                                            style: TextStyle(
                                              fontSize: 12.5,
                                              color: Color(0xFF4B5563),
                                            ),
                                          ),
                                        ),
                                        SizedBox(width: 8),
                                        Flexible(
                                          child: AppText(
                                            'Not available in preview',
                                            textAlign: TextAlign.end,
                                            style: TextStyle(
                                              fontSize: 12.5,
                                              fontWeight: FontWeight.w800,
                                              color: kRoyalNavy,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                    const SizedBox(height: 8),
                                    Row(
                                      children: [
                                        const Expanded(
                                          child: AppText(
                                            'Estimate • no payment taken',
                                            style: TextStyle(
                                              fontSize: 15,
                                              fontWeight: FontWeight.w800,
                                              color: kRoyalNavy,
                                            ),
                                          ),
                                        ),
                                        const SizedBox(width: 8),
                                        AppText(
                                          '₹$grandTotal',
                                          style: const TextStyle(
                                            fontSize: 17,
                                            fontWeight: FontWeight.w800,
                                            color: kRoyalNavy,
                                          ),
                                        ),
                                      ],
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(height: 16),
                              SizedBox(
                                width: double.infinity,
                                height: 48,
                                child: ElevatedButton(
                                  onPressed: () {
                                    Navigator.pop(sheetContext);
                                    Navigator.of(context).pop(
                                      BookingSelection(
                                        days: _days,
                                        requestedDate: _requestedDate,
                                        slot: _slot,
                                        shiftType: _shiftType,
                                        addons: _selectedAddons.toList(),
                                        totalAmount: grandTotal,
                                        siteNote: _siteNoteController.text
                                            .trim(),
                                      ),
                                    );
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                        behavior: SnackBarBehavior.floating,
                                        backgroundColor: kRoyalNavy,
                                        content: AppText(
                                          'Request saved on this device. No provider was contacted and no payment was taken.',
                                        ),
                                      ),
                                    );
                                  },
                                  style: ElevatedButton.styleFrom(
                                    backgroundColor: kRoyalNavy,
                                    foregroundColor: Colors.white,
                                    shape: RoundedRectangleBorder(
                                      borderRadius: BorderRadius.circular(12),
                                    ),
                                  ),
                                  child: const AppText(
                                    'Confirm Booking',
                                    style: TextStyle(
                                      fontSize: 14.5,
                                      fontWeight: FontWeight.w700,
                                    ),
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    );
                  },
                );
              },
              child: AppText(
                'Book $_days ${_days == 1 ? 'Day' : 'Days'} • ₹$grandTotal',
                style: const TextStyle(
                  fontSize: 15.5,
                  fontWeight: FontWeight.w800,
                ),
              ),
            ),
          ),
        ),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              SizedBox(
                height: 245,
                width: double.infinity,
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    ImageFiltered(
                      imageFilter: ImageFilter.blur(sigmaX: 12, sigmaY: 12),
                      child: Image.asset(
                        s.imageAsset,
                        fit: BoxFit.cover,
                        errorBuilder: (_, __, ___) =>
                            Container(color: kRoyalNavy),
                      ),
                    ),
                    Container(
                      decoration: BoxDecoration(
                        gradient: LinearGradient(
                          colors: [
                            kRoyalNavy.withValues(alpha: 0.72),
                            kRoyalNavy.withValues(alpha: 0.88),
                          ],
                          begin: Alignment.topCenter,
                          end: Alignment.bottomCenter,
                        ),
                      ),
                    ),
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 44, 16, 20),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          IconButton(
                            style: IconButton.styleFrom(
                              backgroundColor: Colors.white24,
                              foregroundColor: kRoyalGold,
                            ),
                            onPressed: () => Navigator.of(context).pop(),
                            icon: const Icon(Icons.arrow_back_rounded),
                          ),
                          const Spacer(),
                          Row(
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    AppText(
                                      s.badgeText,
                                      style: const TextStyle(
                                        color: kRoyalGold,
                                        fontSize: 11,
                                        fontWeight: FontWeight.w800,
                                        letterSpacing: 0.6,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      s.headline,
                                      style: const TextStyle(
                                        color: Colors.white,
                                        fontSize: 21,
                                        fontWeight: FontWeight.w800,
                                        height: 1.15,
                                      ),
                                    ),
                                    const SizedBox(height: 6),
                                    AppText(
                                      s.description,
                                      maxLines: 2,
                                      overflow: TextOverflow.ellipsis,
                                      style: const TextStyle(
                                        color: Color(0xFFE5E7EB),
                                        fontSize: 12.5,
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                              const SizedBox(width: 12),
                              Container(
                                width: 90,
                                height: 90,
                                decoration: BoxDecoration(
                                  color: Colors.white,
                                  borderRadius: BorderRadius.circular(16),
                                  border: Border.all(
                                    color: kRoyalGold,
                                    width: 1.3,
                                  ),
                                ),
                                clipBehavior: Clip.antiAlias,
                                child: Image.asset(
                                  s.imageAsset,
                                  fit: BoxFit.cover,
                                  errorBuilder: (_, __, ___) => Icon(
                                    s.fallbackIcon,
                                    size: 36,
                                    color: kRoyalNavy,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    AppText(
                      s.title,
                      style: const TextStyle(
                        fontSize: 23,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 4),
                    AppText(
                      '${s.category} • Provider details are not available in this preview',
                      style: const TextStyle(
                        color: Color(0xFF6B7280),
                        fontSize: 13,
                      ),
                    ),
                    const SizedBox(height: 2),
                    AppText(
                      widget.address,
                      style: const TextStyle(
                        color: Color(0xFF6B7280),
                        fontSize: 12.5,
                      ),
                    ),
                    const SizedBox(height: 14),
                    TrustBookingCard(
                      serviceTitle: s.title,
                      estimatedPrice: '₹$grandTotal',
                      estimatedTime:
                          '$_days ${_days == 1 ? 'day' : 'days'} • $_slot',
                      highlightBadge: _days > 1
                          ? '$_shiftType • $_days days plan'
                          : '$_shiftType • Same-day ready',
                      activeAddons: _selectedAddons.toList(),
                      siteNote: _siteNoteController.text,
                      extraNote: 'Preview only: this request is not sent to a provider. Material costs and final scope must be agreed before work begins.',
                      isVerified: false,
                    ),
                    const SizedBox(height: 10),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.symmetric(
                        horizontal: 12,
                        vertical: 10,
                      ),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(14),
                        border: Border.all(color: kRoyalBorder),
                      ),
                      child: const Wrap(
                        spacing: 12,
                        runSpacing: 6,
                        children: [
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.access_time_filled,
                                size: 15,
                                color: kRoyalGold,
                              ),
                              SizedBox(width: 5),
                              AppText(
                                'On-time arrival',
                                style: TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.shield_outlined,
                                size: 15,
                                color: kRoyalGold,
                              ),
                              SizedBox(width: 5),
                              AppText(
                                'Transparent pricing',
                                style: TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Icon(
                                Icons.event_repeat,
                                size: 15,
                                color: kRoyalGold,
                              ),
                              SizedBox(width: 5),
                              AppText(
                                'Flexible slot change',
                                style: TextStyle(
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 18),
                    const AppText(
                      'Select shift mode',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: _shiftExtraPerDay.entries.map((entry) {
                        final active = _shiftType == entry.key;
                        final label = entry.value == 0
                            ? entry.key
                            : '${entry.key} (+₹${entry.value}/day)';
                        return ChoiceChip(
                          label: AppText(label),
                          selected: active,
                          showCheckmark: false,
                          selectedColor: kRoyalNavy,
                          backgroundColor: Colors.white,
                          labelStyle: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w700,
                            color: active ? kRoyalGoldSoft : kRoyalNavy,
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                            side: BorderSide(
                              color: active ? kRoyalGold : kRoyalBorder,
                            ),
                          ),
                          onSelected: (_) {
                            setState(() => _shiftType = entry.key);
                          },
                        );
                      }).toList(),
                    ),
                    const SizedBox(height: 18),
                    const AppText(
                      'Optional add-ons (per day)',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: _addonRates.entries.map((entry) {
                        final isSelected = _selectedAddons.contains(entry.key);
                        return FilterChip(
                          label: AppText('${entry.key} (+₹${entry.value}/day)'),
                          selected: isSelected,
                          showCheckmark: false,
                          selectedColor: kRoyalGold,
                          backgroundColor: Colors.white,
                          labelStyle: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w800,
                            color: isSelected
                                ? kRoyalNavy
                                : const Color(0xFF374151),
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                            side: BorderSide(
                              color: isSelected ? kRoyalGold : kRoyalBorder,
                            ),
                          ),
                          onSelected: (selected) {
                            setState(() {
                              if (selected) {
                                _selectedAddons.add(entry.key);
                              } else {
                                _selectedAddons.remove(entry.key);
                              }
                            });
                          },
                        );
                      }).toList(),
                    ),
                    const SizedBox(height: 18),
                    const AppText(
                      'Site instructions (optional)',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _siteNoteController,
                      onChanged: (_) => setState(() {}),
                      maxLines: 2,
                      decoration: InputDecoration(
                        hintText: AppTranslations.translate(
                          'Add gate code, floor, parking info, or work notes...',
                          AppLanguageController.locale.value,
                        ),
                        filled: true,
                        fillColor: Colors.white,
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(14),
                          borderSide: const BorderSide(color: kRoyalBorder),
                        ),
                        enabledBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(14),
                          borderSide: const BorderSide(color: kRoyalBorder),
                        ),
                        focusedBorder: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(14),
                          borderSide: const BorderSide(
                            color: kRoyalGold,
                            width: 1.5,
                          ),
                        ),
                      ),
                    ),
                    const SizedBox(height: 18),
                    Container(
                      width: double.infinity,
                      padding: const EdgeInsets.all(14),
                      decoration: BoxDecoration(
                        color: kRoyalGoldSoft,
                        borderRadius: BorderRadius.circular(16),
                        border: Border.all(color: kRoyalBorder),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const AppText(
                            'Live Estimate Breakdown',
                            style: TextStyle(
                              fontSize: 14.5,
                              fontWeight: FontWeight.w800,
                              color: kRoyalNavy,
                            ),
                          ),
                          const SizedBox(height: 10),
                          Row(
                            children: [
                              Expanded(
                                child: AppText(
                                  'Base ($_days ${_days == 1 ? 'day' : 'days'})',
                                  style: const TextStyle(
                                    fontSize: 13,
                                    color: kRoyalNavy,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              AppText(
                                '₹$total',
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Row(
                            children: [
                              Expanded(
                                child: AppText(
                                  'Shift & Add-ons (₹${((grandTotal - total) / _days).round()}/day avg)',
                                  style: const TextStyle(
                                    fontSize: 13,
                                    color: kRoyalNavy,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              AppText(
                                '₹${grandTotal - total}',
                                style: const TextStyle(
                                  fontSize: 13,
                                  fontWeight: FontWeight.w700,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                          const Divider(height: 16, color: kRoyalBorder),
                          Row(
                            children: [
                              const Expanded(
                                child: AppText(
                                  'Estimated Payable',
                                  style: TextStyle(
                                    fontSize: 15,
                                    fontWeight: FontWeight.w800,
                                    color: kRoyalNavy,
                                  ),
                                ),
                              ),
                              const SizedBox(width: 8),
                              AppText(
                                '₹$grandTotal',
                                style: const TextStyle(
                                  fontSize: 16.5,
                                  fontWeight: FontWeight.w800,
                                  color: kRoyalNavy,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [1, 2, 3].map((d) {
                        final active = _days == d;
                        return Expanded(
                          child: Padding(
                            padding: EdgeInsets.only(right: d < 3 ? 10 : 0),
                            child: InkWell(
                              onTap: () => setState(() => _days = d),
                              borderRadius: BorderRadius.circular(14),
                              child: Container(
                                padding: const EdgeInsets.symmetric(
                                  vertical: 12,
                                ),
                                decoration: BoxDecoration(
                                  color: active ? kRoyalNavy : Colors.white,
                                  borderRadius: BorderRadius.circular(14),
                                  border: Border.all(
                                    color: active ? kRoyalGold : kRoyalBorder,
                                    width: active ? 1.3 : 1,
                                  ),
                                ),
                                child: Column(
                                  children: [
                                    AppText(
                                      '$d ${d == 1 ? 'Day' : 'Days'}',
                                      style: TextStyle(
                                        fontWeight: FontWeight.w800,
                                        color: active
                                            ? Colors.white
                                            : kRoyalNavy,
                                      ),
                                    ),
                                    const SizedBox(height: 3),
                                    AppText(
                                      '₹${s.priceFor(d)}',
                                      style: TextStyle(
                                        fontSize: 12.5,
                                        fontWeight: FontWeight.w800,
                                        color: active
                                            ? kRoyalGold
                                            : const Color(0xFF4B5563),
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            ),
                          ),
                        );
                      }).toList(),
                    ),
                    const SizedBox(height: 18),
                    const AppText(
                      'Select date',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 8),
                    SizedBox(
                      width: double.infinity,
                      child: OutlinedButton.icon(
                        onPressed: _selectRequestedDate,
                        style: OutlinedButton.styleFrom(
                          foregroundColor: kRoyalNavy,
                          backgroundColor: Colors.white,
                          side: const BorderSide(color: kRoyalGold),
                          padding: const EdgeInsets.symmetric(vertical: 14),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14),
                          ),
                        ),
                        icon: const Icon(Icons.calendar_month_rounded),
                        label: AppText(
                          MaterialLocalizations.of(context)
                              .formatMediumDate(_requestedDate),
                        ),
                      ),
                    ),
                    const SizedBox(height: 4),
                    const AppText(
                      'Requested date only; availability must be confirmed by the service provider.',
                      style: TextStyle(color: Color(0xFF6B7280), fontSize: 12),
                    ),
                    const SizedBox(height: 18),
                    const AppText(
                      'Arrival slot',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.w800,
                        color: kRoyalNavy,
                      ),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: _slots.map((sl) {
                        final active = sl == _slot;
                        return ChoiceChip(
                          label: AppText(sl),
                          selected: active,
                          showCheckmark: false,
                          selectedColor: kRoyalNavy,
                          backgroundColor: Colors.white,
                          labelStyle: TextStyle(
                            fontSize: 12.5,
                            fontWeight: FontWeight.w700,
                            color: active ? kRoyalGoldSoft : kRoyalNavy,
                          ),
                          shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(12),
                            side: BorderSide(
                              color: active ? kRoyalGold : kRoyalBorder,
                            ),
                          ),
                          onSelected: (_) => setState(() => _slot = sl),
                        );
                      }).toList(),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _SnabbitBookingsView extends StatelessWidget {
  final List<BookingModel> bookings;
  final Widget backendBookings;
  final VoidCallback onGoHome;
  final ValueChanged<BookingModel> onSosTap;
  final ValueChanged<BookingModel> onRebook;
  final ValueChanged<BookingModel> onCancel;
  final ValueChanged<BookingModel> onReschedule;

  const _SnabbitBookingsView({
    required this.bookings,
    required this.backendBookings,
    required this.onGoHome,
    required this.onSosTap,
    required this.onRebook,
    required this.onCancel,
    required this.onReschedule,
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kRoyalIvory,
      appBar: AppBar(
        backgroundColor: kRoyalIvory,
        leading: IconButton(
          onPressed: onGoHome,
          icon: const Icon(Icons.arrow_back_rounded, color: kRoyalNavy),
        ),
        title: const AppText(
          'My Bookings',
          style: TextStyle(fontWeight: FontWeight.w800, color: kRoyalNavy),
        ),
      ),
      body: Column(
        children: [
          backendBookings,
          Expanded(
            child: bookings.isEmpty
                ? Center(
                    child: Padding(
                      padding: const EdgeInsets.all(28),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Container(
                            width: 76,
                            height: 76,
                            decoration: BoxDecoration(
                              color: kRoyalGoldSoft,
                              borderRadius: BorderRadius.circular(24),
                              border: Border.all(color: kRoyalBorder),
                            ),
                            child: const Icon(
                              Icons.event_note_rounded,
                              color: kRoyalNavy,
                              size: 36,
                            ),
                          ),
                          const SizedBox(height: 16),
                          const AppText(
                            'No service requests yet',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: kRoyalNavy,
                              fontSize: 18,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          const SizedBox(height: 6),
                          const AppText(
                            'Choose a service to create a request preview. In this demo, it stays on this device and is not sent to a provider.',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: Color(0xFF6B7280),
                              fontSize: 13,
                              height: 1.4,
                            ),
                          ),
                          const SizedBox(height: 18),
                          FilledButton.icon(
                            style: FilledButton.styleFrom(
                              backgroundColor: kRoyalNavy,
                              foregroundColor: Colors.white,
                              side: const BorderSide(color: kRoyalGold),
                            ),
                            onPressed: onGoHome,
                            icon: const Icon(Icons.search_rounded),
                            label: const AppText('Explore services'),
                          ),
                        ],
                      ),
                    ),
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
                    itemCount: bookings.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (context, idx) {
                      final b = bookings[idx];
                      final isCancelled = b.status.startsWith('Cancelled');
                      return Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(18),
                          border: Border.all(color: kRoyalBorder),
                          boxShadow: const [
                            BoxShadow(
                              color: Color(0x0A0B132B),
                              blurRadius: 10,
                              offset: Offset(0, 4),
                            ),
                          ],
                        ),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Container(
                                  width: 54,
                                  height: 54,
                                  decoration: BoxDecoration(
                                    color: kRoyalGoldSoft,
                                    borderRadius: BorderRadius.circular(14),
                                    border: Border.all(color: kRoyalBorder),
                                  ),
                                  clipBehavior: Clip.antiAlias,
                                  child: Image.asset(
                                    b.service.imageAsset,
                                    fit: BoxFit.cover,
                                    errorBuilder: (_, __, ___) => Icon(
                                      b.service.fallbackIcon,
                                      color: kRoyalNavy,
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      AppText(
                                        '${b.service.title} • ${b.days} ${b.days == 1 ? 'Day' : 'Days'}',
                                        style: const TextStyle(
                                          fontWeight: FontWeight.w800,
                                          color: kRoyalNavy,
                                        ),
                                      ),
                                      AppText(
                                        'Provider not assigned • ${b.slot}',
                                        style: const TextStyle(
                                          fontSize: 12,
                                          color: Color(0xFF4B5563),
                                        ),
                                      ),
                                      AppText(
                                        '${b.bookingId} • ${b.status}',
                                        style: const TextStyle(
                                          fontSize: 11,
                                          fontWeight: FontWeight.w700,
                                          color: Color(0xFF8A6413),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                AppText(
                                  '₹${b.totalAmount}',
                                  style: const TextStyle(
                                    fontWeight: FontWeight.w800,
                                    fontSize: 15,
                                    color: kRoyalNavy,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            AppText(
                              'Arrival date: ${MaterialLocalizations.of(context).formatMediumDate(b.requestedDate)}',
                              style: const TextStyle(
                                color: Color(0xFF4B5563),
                                fontSize: 12,
                              ),
                            ),
                            const SizedBox(height: 6),
                            AppText(
                              '${b.shiftType} • ${b.addons.isEmpty ? 'No add-ons' : b.addons.join(', ')}',
                              style: const TextStyle(
                                color: Color(0xFF4B5563),
                                fontSize: 12,
                              ),
                            ),
                            if (b.siteNote.isNotEmpty) ...[
                              const SizedBox(height: 6),
                              AppText(
                                'Site note: ${b.siteNote}',
                                style: const TextStyle(
                                  color: Color(0xFF4B5563),
                                  fontSize: 12,
                                ),
                              ),
                            ],
                            const SizedBox(height: 6),
                            const AppText(
                              'Estimate only • no payment taken',
                              style: TextStyle(
                                color: Color(0xFF6B7280),
                                fontSize: 11,
                              ),
                            ),
                            Align(
                              alignment: Alignment.centerRight,
                              child: Wrap(
                                spacing: 4,
                                children: [
                                  TextButton.icon(
                                    onPressed: () => onRebook(b),
                                    icon: const Icon(
                                      Icons.replay_rounded,
                                      size: 18,
                                    ),
                                    label: const AppText('Book again'),
                                  ),
                                  if (!isCancelled) ...[
                                    TextButton.icon(
                                      onPressed: () => onReschedule(b),
                                      icon: const Icon(
                                        Icons.event_repeat_rounded,
                                        size: 18,
                                      ),
                                      label: const AppText('Reschedule'),
                                    ),
                                    TextButton.icon(
                                      onPressed: () => onCancel(b),
                                      style: TextButton.styleFrom(
                                        foregroundColor: const Color(
                                          0xFFB42318,
                                        ),
                                      ),
                                      icon: const Icon(
                                        Icons.cancel_outlined,
                                        size: 18,
                                      ),
                                      label: const AppText('Cancel booking'),
                                    ),
                                    TextButton.icon(
                                      onPressed: () => onSosTap(b),
                                      style: TextButton.styleFrom(
                                        foregroundColor: const Color(
                                          0xFFB42318,
                                        ),
                                      ),
                                      icon: const Icon(
                                        Icons.sos_rounded,
                                        size: 18,
                                      ),
                                      label: const AppText('Emergency help'),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ],
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}

class _BackendBookingsPanel extends StatefulWidget {
  final bool showAccountActions;
  final bool showBookingList;

  const _BackendBookingsPanel({
    this.showAccountActions = true,
    this.showBookingList = true,
  });

  @override
  State<_BackendBookingsPanel> createState() => _BackendBookingsPanelState();
}

class _BackendBookingsPanelState extends State<_BackendBookingsPanel> {
  final LabourMitraApi _api = LabourMitraApi.instance;
  final List<RemoteBooking> _bookings = [];
  Timer? _pollTimer;
  bool _checkingSession = true;
  bool _signedIn = false;
  bool _refreshing = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _restoreSession();
  }

  @override
  void dispose() {
    _pollTimer?.cancel();
    super.dispose();
  }

  Future<void> _restoreSession() async {
    try {
      final signedIn = await _api.hasSession();
      if (!mounted) return;
      setState(() {
        _signedIn = signedIn;
        _checkingSession = false;
      });
      if (signedIn && widget.showBookingList) {
        await _refreshBookings();
        _startPolling();
      }
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _checkingSession = false;
        _error = error.message;
      });
    }
  }

  void _startPolling() {
    _pollTimer?.cancel();
    _pollTimer = Timer.periodic(
      const Duration(seconds: 10),
      (_) => _refreshBookings(),
    );
  }

  Future<void> _refreshBookings() async {
    if (_refreshing || !_signedIn) return;
    setState(() {
      _refreshing = true;
      _error = null;
    });
    try {
      final bookings = await _api.fetchCustomerBookings();
      final refreshed = bookings;
      if (!mounted) return;
      setState(() {
        _bookings
          ..clear()
          ..addAll(refreshed);
        _signedIn = true;
      });
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() {
        _error = error.message;
        if (error.message.contains('session expired')) _signedIn = false;
      });
    } finally {
      if (mounted) setState(() => _refreshing = false);
    }
  }

  Future<void> _showLoginDialog() async {
    final mobileController = TextEditingController();
    final passwordController = TextEditingController();
    final credentials = await showDialog<Map<String, String>>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const AppText('Sign in to LabourMitra'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              controller: mobileController,
              keyboardType: TextInputType.phone,
              maxLength: 10,
              decoration: const InputDecoration(labelText: 'Mobile number'),
            ),
            TextField(
              controller: passwordController,
              obscureText: true,
              decoration: const InputDecoration(labelText: 'Password'),
              onSubmitted: (_) => Navigator.pop(dialogContext, {
                'mobile': mobileController.text,
                'password': passwordController.text,
              }),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(dialogContext),
            child: const AppText('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(dialogContext, {
              'mobile': mobileController.text,
              'password': passwordController.text,
            }),
            child: const AppText('Sign in'),
          ),
        ],
      ),
    );
    mobileController.dispose();
    passwordController.dispose();
    if (credentials == null || !mounted) return;

    setState(() {
      _refreshing = true;
      _error = null;
    });
    try {
      await _api.login(
        mobile: credentials['mobile'] ?? '',
        password: credentials['password'] ?? '',
      );
      if (!mounted) return;
      setState(() {
        _signedIn = true;
        _refreshing = false;
      });
      if (widget.showBookingList) {
        await _refreshBookings();
        _startPolling();
      }
    } on ApiException catch (error) {
      if (!mounted) return;
      setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _refreshing = false);
    }
  }

  Future<void> _logout() async {
    setState(() {
      _refreshing = true;
      _error = null;
    });
    try {
      await _api.logout();
      if (!mounted) return;
      _pollTimer?.cancel();
      setState(() {
        _signedIn = false;
        _bookings.clear();
      });
    } on ApiException catch (error) {
      if (mounted) setState(() => _error = error.message);
    } finally {
      if (mounted) setState(() => _refreshing = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: kRoyalBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(
                child: AppText(
                  widget.showAccountActions
                      ? 'LabourMitra account'
                      : 'Backend bookings',
                  style: const TextStyle(
                    color: kRoyalNavy,
                    fontWeight: FontWeight.w800,
                  ),
                ),
              ),
              if (widget.showAccountActions) ...[
                if (_checkingSession || _refreshing)
                  const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                else if (_signedIn) ...[
                  const AppText(
                    'Signed in',
                    style: TextStyle(
                      color: Color(0xFF16803C),
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                  IconButton(
                    tooltip: 'Sign out',
                    visualDensity: VisualDensity.compact,
                    onPressed: _logout,
                    icon: const Icon(Icons.logout_rounded),
                  ),
                ] else
                  TextButton(
                    onPressed: _checkingSession ? null : _showLoginDialog,
                    child: const AppText('Sign in'),
                  ),
              ] else if (_refreshing)
                const SizedBox(
                  width: 18,
                  height: 18,
                  child: CircularProgressIndicator(strokeWidth: 2),
                )
              else if (_signedIn)
                IconButton(
                  tooltip: 'Refresh bookings',
                  visualDensity: VisualDensity.compact,
                  onPressed: _refreshBookings,
                  icon: const Icon(Icons.refresh_rounded),
                ),
            ],
          ),
          if (_error != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: AppText(
                _error!,
                style: TextStyle(color: Colors.red.shade700, fontSize: 12),
              ),
            )
          else if (!_checkingSession && !_signedIn)
            const AppText(
              'Sign in from the Profile tab to load your server bookings.',
              style: TextStyle(color: Color(0xFF6B7280), fontSize: 12),
            )
          else if (_signedIn && !widget.showBookingList)
            const AppText(
              'Your LabourMitra session is active.',
              style: TextStyle(color: Color(0xFF6B7280), fontSize: 12),
            )
          else if (_signedIn && _bookings.isEmpty && !_refreshing)
            const AppText(
              'No server bookings were returned.',
              style: TextStyle(color: Color(0xFF6B7280), fontSize: 12),
            ),
          if (widget.showBookingList)
            ..._bookings.map(
              (booking) => ListTile(
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: AppText(
                  '${booking.category} • Booking #${booking.id}',
                  style: const TextStyle(
                    color: kRoyalNavy,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                subtitle: AppText(
                  '${booking.status} • ${booking.bookingDate}',
                  style: const TextStyle(fontSize: 12),
                ),
              ),
            ),
        ],
      ),
    );
  }
}
