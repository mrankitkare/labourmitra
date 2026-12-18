import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app_localization.dart';

// ---------------------------------------------------------------------------
// SHARED IN-MEMORY APP STATE (Update anywhere -> reflects everywhere)
// ---------------------------------------------------------------------------
class AppState {
  static const _firstNameKey = 'profile_first_name';
  static const _lastNameKey = 'profile_last_name';
  static const _mobileKey = 'profile_mobile';
  static const _emailKey = 'profile_email';
  static const _walletKey = 'wallet_preview_balance';
  static const _addressKey = 'selected_service_address';
  static const _addressesKey = 'saved_service_addresses';
  static const _upcomingBookingsKey = 'upcoming_preview_bookings';
  static const _previousBookingsKey = 'previous_preview_bookings';
  static bool _initialized = false;
  static Timer? _saveTimer;

  static final ValueNotifier<String> firstName = ValueNotifier('Aditya');
  static final ValueNotifier<String> lastName = ValueNotifier('Ganesh');
  static final ValueNotifier<String> mobile = ValueNotifier('6266067932');
  static final ValueNotifier<String> email = ValueNotifier('');
  static final ValueNotifier<double> walletBalance = ValueNotifier(0.0);
  static final ValueNotifier<String> selectedAddress = ValueNotifier(
    '7, Vaibhav Lakshmi Nagar, Nyay Nagar, Indore',
  );
  static final ValueNotifier<List<String>> savedAddresses = ValueNotifier([
    '7, Vaibhav Lakshmi Nagar, Nyay Nagar, Indore',
    'Vijay Nagar, Indore, MP',
    'Krishn Vihar Colony, Nyay Nagar, Indore',
  ]);
  static final ValueNotifier<List<dynamic>> upcomingBookings =
      ValueNotifier<List<dynamic>>([]);
  static final ValueNotifier<List<dynamic>> previousBookings =
      ValueNotifier<List<dynamic>>([]);
  static final ValueNotifier<String?> persistenceError = ValueNotifier(null);

  static String get fullName => '${firstName.value} ${lastName.value}'.trim();

  static Future<void> initialize() async {
    if (_initialized) return;
    final preferences = await SharedPreferences.getInstance();
    firstName.value = preferences.getString(_firstNameKey) ?? firstName.value;
    lastName.value = preferences.getString(_lastNameKey) ?? lastName.value;
    mobile.value = preferences.getString(_mobileKey) ?? mobile.value;
    email.value = preferences.getString(_emailKey) ?? email.value;
    walletBalance.value = preferences.getDouble(_walletKey) ?? 0;
    selectedAddress.value =
        preferences.getString(_addressKey) ?? selectedAddress.value;
    savedAddresses.value =
        preferences.getStringList(_addressesKey) ?? savedAddresses.value;

    final upcomingJson = preferences.getString(_upcomingBookingsKey);
    if (upcomingJson != null) {
      upcomingBookings.value = (jsonDecode(upcomingJson) as List<dynamic>)
          .cast<Map<String, dynamic>>();
    }
    final previousJson = preferences.getString(_previousBookingsKey);
    if (previousJson != null) {
      previousBookings.value = (jsonDecode(previousJson) as List<dynamic>)
          .cast<Map<String, dynamic>>();
    }

    _initialized = true;
    for (final notifier in <ValueNotifier<dynamic>>[
      firstName,
      lastName,
      mobile,
      email,
      walletBalance,
      selectedAddress,
      savedAddresses,
      upcomingBookings,
      previousBookings,
    ]) {
      notifier.addListener(_scheduleSave);
    }
  }

  static void _scheduleSave() {
    if (!_initialized) return;
    _saveTimer?.cancel();
    _saveTimer = Timer(const Duration(milliseconds: 250), _save);
  }

  static Future<void> _save() async {
    try {
      final preferences = await SharedPreferences.getInstance();
      await preferences.setString(_firstNameKey, firstName.value);
      await preferences.setString(_lastNameKey, lastName.value);
      await preferences.setString(_mobileKey, mobile.value);
      await preferences.setString(_emailKey, email.value);
      await preferences.setDouble(_walletKey, walletBalance.value);
      await preferences.setString(_addressKey, selectedAddress.value);
      await preferences.setStringList(_addressesKey, savedAddresses.value);
      await preferences.setString(
        _upcomingBookingsKey,
        jsonEncode(upcomingBookings.value),
      );
      await preferences.setString(
        _previousBookingsKey,
        jsonEncode(previousBookings.value),
      );
      persistenceError.value = null;
    } catch (error) {
      persistenceError.value = 'Could not save local app data: $error';
    }
  }
}

const Color kProfileNavy = Color(0xFF0B132B);
const Color kProfileGold = Color(0xFFC69214);
const Color kPrimaryGreen = kProfileNavy;
const Color kSoftBg = Color(0xFFFAF8F5);
const Color kSlate = Color(0xFF334155);

// ---------------------------------------------------------------------------
// 1. PROFILE SCREEN
// ---------------------------------------------------------------------------
class ProfileScreen extends StatelessWidget {
  final int bookingCount;
  final VoidCallback? onOpenBookings;
  final ValueChanged<String>? onAddressSelected;

  const ProfileScreen({
    super.key,
    this.bookingCount = 0,
    this.onOpenBookings,
    this.onAddressSelected,
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF7F5EF),
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(18, 16, 18, 126),
          children: [
            AnimatedBuilder(
              animation: Listenable.merge([
                AppState.firstName,
                AppState.lastName,
                AppState.mobile,
              ]),
              builder: (context, _) {
                final name = AppState.fullName.trim();
                final initial = name.isEmpty ? 'U' : name[0].toUpperCase();
                return Container(
                  clipBehavior: Clip.antiAlias,
                  decoration: BoxDecoration(
                    gradient: const LinearGradient(
                      colors: [kProfileNavy, Color(0xFF172554)],
                      begin: Alignment.topLeft,
                      end: Alignment.bottomRight,
                    ),
                    borderRadius: BorderRadius.circular(26),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x1F0B132B),
                        blurRadius: 22,
                        offset: Offset(0, 10),
                      ),
                    ],
                  ),
                  child: Stack(
                    children: [
                      Positioned(
                        right: -42,
                        top: -54,
                        child: Container(
                          width: 168,
                          height: 168,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            border: Border.all(
                              color: Colors.white.withValues(alpha: 0.08),
                              width: 24,
                            ),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.fromLTRB(20, 20, 20, 22),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Row(
                              children: [
                                Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    color: kProfileGold,
                                    shape: BoxShape.circle,
                                  ),
                                ),
                                const SizedBox(width: 8),
                                const AppText(
                                  'YOUR LABOURMITRA ACCOUNT',
                                  style: TextStyle(
                                    color: Color(0xFFE9D9A7),
                                    fontSize: 10.5,
                                    fontWeight: FontWeight.w800,
                                    letterSpacing: 1.1,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 22),
                            Row(
                              children: [
                                Container(
                                  padding: const EdgeInsets.all(3),
                                  decoration: BoxDecoration(
                                    shape: BoxShape.circle,
                                    border: Border.all(
                                      color: kProfileGold,
                                      width: 1.5,
                                    ),
                                  ),
                                  child: CircleAvatar(
                                    radius: 29,
                                    backgroundColor: const Color(0xFFF7F0DA),
                                    child: AppText(
                                      initial,
                                      style: const TextStyle(
                                        color: kProfileNavy,
                                        fontSize: 25,
                                        fontWeight: FontWeight.w800,
                                      ),
                                    ),
                                  ),
                                ),
                                const SizedBox(width: 14),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      AppText(
                                        name.isEmpty ? 'Welcome' : name,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: const TextStyle(
                                          color: Colors.white,
                                          fontSize: 20,
                                          fontWeight: FontWeight.w800,
                                        ),
                                      ),
                                      const SizedBox(height: 5),
                                      AppText(
                                        '+91 ${AppState.mobile.value}',
                                        style: const TextStyle(
                                          color: Color(0xFFCBD5E1),
                                          fontSize: 13,
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                                const SizedBox(width: 8),
                                IconButton(
                                  tooltip: AppTranslations.translate(
                                    'Edit profile',
                                    AppLanguageController.locale.value,
                                  ),
                                  onPressed: () => Navigator.push(
                                    context,
                                    MaterialPageRoute(
                                      builder: (_) =>
                                          const ProfileDetailsScreen(),
                                    ),
                                  ),
                                  style: IconButton.styleFrom(
                                    backgroundColor: Colors.white.withValues(
                                      alpha: 0.1,
                                    ),
                                    foregroundColor: const Color(0xFFE9D9A7),
                                  ),
                                  icon: const Icon(
                                    Icons.edit_outlined,
                                    size: 19,
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 20),
                            Container(
                              padding: const EdgeInsets.only(top: 14),
                              decoration: const BoxDecoration(
                                border: Border(
                                  top: BorderSide(color: Color(0x33FFFFFF)),
                                ),
                              ),
                              child: const Row(
                                children: [
                                  Icon(
                                    Icons.handyman_outlined,
                                    color: Color(0xFFE9D9A7),
                                    size: 17,
                                  ),
                                  SizedBox(width: 8),
                                  Expanded(
                                    child: AppText(
                                      'Home services, bookings and payments in one place',
                                      style: TextStyle(
                                        color: Color(0xFFE2E8F0),
                                        fontSize: 11.5,
                                        height: 1.35,
                                      ),
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                );
              },
            ),
            const SizedBox(height: 22),
            GestureDetector(
              onTap: () {
                ScaffoldMessenger.of(context).showSnackBar(
                  const SnackBar(
                    content: AppText(
                      'LabourMitra Pass: 3 Visits for ₹165 coming soon!',
                    ),
                  ),
                );
              },
              child: Container(
                padding: const EdgeInsets.fromLTRB(16, 16, 14, 16),
                decoration: BoxDecoration(
                  color: const Color(0xFFFFFCF4),
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: const Color(0xFFE8D9B6)),
                ),
                child: Row(
                  children: [
                    Container(
                      width: 46,
                      height: 46,
                      decoration: BoxDecoration(
                        color: const Color(0xFFF4E8C8),
                        borderRadius: BorderRadius.circular(15),
                      ),
                      child: const Icon(
                        Icons.confirmation_number_outlined,
                        color: kProfileNavy,
                        size: 23,
                      ),
                    ),
                    const SizedBox(width: 13),
                    const Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          AppText(
                            'MITRA PASS  ·  COMING SOON',
                            style: TextStyle(
                              color: Color(0xFF8A6413),
                              fontSize: 9.5,
                              fontWeight: FontWeight.w800,
                              letterSpacing: 0.7,
                            ),
                          ),
                          SizedBox(height: 5),
                          AppText(
                            '3 visits for ₹165',
                            style: TextStyle(
                              color: kProfileNavy,
                              fontSize: 16,
                              fontWeight: FontWeight.w800,
                            ),
                          ),
                          SizedBox(height: 2),
                          AppText(
                            'A little more value for repeat jobs',
                            style: TextStyle(
                              color: Color(0xFF64748B),
                              fontSize: 11,
                            ),
                          ),
                        ],
                      ),
                    ),
                    const Icon(
                      Icons.arrow_forward_ios_rounded,
                      size: 15,
                      color: kProfileNavy,
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 24),
            const _ProfileSectionHeading(
              title: 'AT A GLANCE',
              detail: 'Your everyday essentials',
            ),
            const SizedBox(height: 11),
            Row(
              children: [
                _QuickCard(
                  icon: Icons.event_note_rounded,
                  label: 'My bookings\n($bookingCount)',
                  onTap:
                      onOpenBookings ??
                      () => Navigator.push(
                        context,
                        MaterialPageRoute(
                          builder: (_) => const MyBookingsScreen(),
                        ),
                      ),
                ),
                const SizedBox(width: 10),
                ValueListenableBuilder<double>(
                  valueListenable: AppState.walletBalance,
                  builder: (context, balance, _) {
                    return _QuickCard(
                      icon: Icons.account_balance_wallet_outlined,
                      label: 'Mitra Money',
                      badgeText: '₹${balance.toStringAsFixed(0)}',
                      onTap: () => Navigator.push(
                        context,
                        MaterialPageRoute(builder: (_) => const WalletScreen()),
                      ),
                    );
                  },
                ),
                const SizedBox(width: 10),
                _QuickCard(
                  icon: Icons.support_agent_rounded,
                  label: 'Help & support',
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute(
                      builder: (_) => const HelpSupportScreen(),
                    ),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 24),
            const _ProfileSectionHeading(
              title: 'ACCOUNT & PREFERENCES',
              detail: 'Places, information and privacy',
            ),
            const SizedBox(height: 11),
            Container(
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(22),
                border: Border.all(color: const Color(0xFFE9E5DC)),
              ),
              child: Column(
                children: [
                  _MenuTile(
                    icon: Icons.location_on_outlined,
                    title: 'Saved addresses',
                    subtitle: 'Select or manage a service location',
                    onTap: () => _showSavedAddresses(context),
                  ),
                  const Divider(height: 1, indent: 68, endIndent: 16),
                  _MenuTile(
                    icon: Icons.auto_awesome_outlined,
                    title: 'About LabourMitra',
                    subtitle: 'How we bring trusted help closer',
                    onTap: () => _showInfoDialog(
                      context,
                      'About LabourMitra',
                      'LabourMitra helps you find local helpers, mistris, and technicians for home and site work in Indore. Browse a service, choose a slot, and review the estimate before confirming a booking.',
                    ),
                  ),
                  const Divider(height: 1, indent: 68, endIndent: 16),
                  _MenuTile(
                    icon: Icons.translate_rounded,
                    title: 'Language',
                    subtitle: 'Choose English, Hindi, or Marathi',
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => const LanguageSettingsScreen(),
                      ),
                    ),
                  ),
                  const Divider(height: 1, indent: 68, endIndent: 16),
                  _MenuTile(
                    icon: Icons.shield_outlined,
                    title: 'Legal & privacy',
                    subtitle: 'Read how this preview handles your data',
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => const PrivacyPolicyScreen(),
                      ),
                    ),
                  ),
                  const Divider(height: 1, indent: 68, endIndent: 16),
                  _MenuTile(
                    icon: Icons.logout_rounded,
                    title: 'Sign out',
                    subtitle: 'Sign-in is not enabled in this preview',
                    onTap: () => _showLogoutDialog(context),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 22),
            const Center(
              child: AppText(
                'LABOURMITRA  ·  VERSION 1.0.0',
                style: TextStyle(
                  color: Color(0xFF8A8F98),
                  fontSize: 9.5,
                  fontWeight: FontWeight.w700,
                  letterSpacing: 1,
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  void _showSavedAddresses(BuildContext context) {
    final controller = TextEditingController();
    showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      backgroundColor: kSoftBg,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (ctx) => Padding(
        padding: EdgeInsets.fromLTRB(
          16,
          20,
          16,
          MediaQuery.of(ctx).viewInsets.bottom + 20,
        ),
        child: ValueListenableBuilder<List<String>>(
          valueListenable: AppState.savedAddresses,
          builder: (context, addresses, _) => Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const AppText(
                'Saved Addresses',
                style: TextStyle(
                  color: kProfileNavy,
                  fontSize: 18,
                  fontWeight: FontWeight.w800,
                ),
              ),
              const SizedBox(height: 4),
              const AppText(
                'Choose an address to use in your preview booking requests.',
                style: TextStyle(color: Color(0xFF64748B), fontSize: 12),
              ),
              const SizedBox(height: 12),
              if (addresses.isEmpty)
                Container(
                  width: double.infinity,
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: kSoftBg,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: const Color(0xFFE6E0D4)),
                  ),
                  child: const AppText(
                    'No saved addresses yet. Add one below to make future bookings quicker.',
                    style: TextStyle(color: Color(0xFF475569), fontSize: 13),
                  ),
                ),
              ...addresses.asMap().entries.map(
                (entry) => ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(
                    Icons.location_on_outlined,
                    color: kProfileNavy,
                  ),
                  title: AppText(entry.value),
                  subtitle: entry.value == AppState.selectedAddress.value
                      ? const AppText('Current service address')
                      : null,
                  trailing: IconButton(
                    tooltip: AppTranslations.translate(
                      'Remove address',
                      AppLanguageController.locale.value,
                    ),
                    icon: const Icon(
                      Icons.delete_outline,
                      color: Colors.redAccent,
                    ),
                    onPressed: () {
                      final updated = List<String>.from(addresses)
                        ..removeAt(entry.key);
                      AppState.savedAddresses.value = updated;
                      if (AppState.selectedAddress.value == entry.value) {
                        final nextAddress = updated.isEmpty
                            ? ''
                            : updated.first;
                        AppState.selectedAddress.value = nextAddress;
                        onAddressSelected?.call(nextAddress);
                      }
                    },
                  ),
                  onTap: () {
                    AppState.selectedAddress.value = entry.value;
                    onAddressSelected?.call(entry.value);
                    Navigator.pop(ctx);
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(
                        content: AppText('Service address updated.'),
                      ),
                    );
                  },
                ),
              ),
              const SizedBox(height: 8),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: controller,
                      decoration: InputDecoration(
                        hintText: AppTranslations.translate(
                          'Add new address...',
                          AppLanguageController.locale.value,
                        ),
                        border: OutlineInputBorder(),
                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: kProfileGold),
                        ),
                        isDense: true,
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: kPrimaryGreen,
                      foregroundColor: Colors.white,
                      side: const BorderSide(color: kProfileGold),
                    ),
                    onPressed: () {
                      final address = controller.text.trim();
                      if (address.isEmpty) {
                        ScaffoldMessenger.of(context).showSnackBar(
                          const SnackBar(
                            content: AppText('Enter an address to save it.'),
                          ),
                        );
                        return;
                      }
                      AppState.savedAddresses.value = [...addresses, address];
                      controller.clear();
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: AppText('Address saved.')),
                      );
                    },
                    child: const AppText(
                      'Add',
                      style: TextStyle(color: Colors.white),
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    ).whenComplete(controller.dispose);
  }

  void _showInfoDialog(BuildContext context, String title, String content) {
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        backgroundColor: kSoftBg,
        icon: const Icon(Icons.info_outline_rounded, color: kProfileGold),
        title: AppText(
          title,
          style: const TextStyle(
            color: kProfileNavy,
            fontWeight: FontWeight.w800,
          ),
        ),
        content: AppText(
          content,
          style: const TextStyle(height: 1.45, color: Color(0xFF475569)),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            style: TextButton.styleFrom(foregroundColor: kProfileNavy),
            child: const AppText('Close'),
          ),
        ],
      ),
    );
  }

  void _showLogoutDialog(BuildContext context) {
    showDialog(
      context: context,
      builder: (_) => AlertDialog(
        backgroundColor: kSoftBg,
        title: const AppText('Sign-in is unavailable'),
        content: const AppText(
          'This preview has no account sign-in, so there is no session to end.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const AppText('Close'),
          ),
        ],
      ),
    );
  }
}

class PrivacyPolicyScreen extends StatelessWidget {
  const PrivacyPolicyScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        foregroundColor: kProfileNavy,
        title: const AppText(
          'Privacy & data use',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
        children: [
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: const Color(0xFFFFFCF4),
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: const Color(0xFFE8D9B6)),
            ),
            child: const Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.info_outline_rounded, color: kProfileGold),
                SizedBox(width: 10),
                Expanded(
                  child: AppText(
                    'This is a demo preview, not a production service. This notice describes what this app build currently does.',
                    style: TextStyle(
                      color: kProfileNavy,
                      fontSize: 13,
                      height: 1.4,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          const _PrivacySection(
            title: 'Information used in this preview',
            body: 'Profile details, service addresses, booking choices, and booking summaries are stored locally on this device so they can be restored after the app restarts. This preview has no connected LabourMitra account or booking server. Booking requests are not sent to workers.',
          ),
          const _PrivacySection(
            title: 'Location',
            body: 'The app requests device location only after you tap “Use Current Location”. Your device asks for permission. The resulting address is saved locally if you confirm it; this build does not send your coordinates to a LabourMitra server. You can deny or revoke location permission in your device settings.',
          ),
          const _PrivacySection(
            title: 'Calls and emergency actions',
            body: 'If you tap “Call 112”, the app asks your device to open its phone/dialer app. It does not place the call automatically and does not send an SOS alert to a LabourMitra safety team.',
          ),
          const _PrivacySection(
            title: 'Payments',
            body: 'No payment gateway is connected in this preview. Wallet amounts and on-screen estimates are not real money; no payment is charged and no real wallet funds are credited.',
          ),
          const _PrivacySection(
            title: 'Sharing and analytics',
            body: 'This app build has no connected LabourMitra backend, advertising SDK, or analytics service. Location permission and phone calls are handled through your device operating system when you choose those actions.',
          ),
          const _PrivacySection(
            title: 'Storage and deletion',
            body: 'The app stores the information above locally on this device, not in a LabourMitra account. Do not enter sensitive information. Saved local data remains until you change it or clear the app storage in your device settings. Account deletion and data export are not available because account storage is not enabled.',
          ),
          const _PrivacySection(
            title: 'Before a public launch',
            body: 'This is a plain-language preview notice, not legal advice or a complete production privacy policy. Before public release, the app owner must confirm actual data flows and add the responsible business identity, contact details, service providers, retention periods, user rights, and applicable legal terms.',
          ),
          const Padding(
            padding: EdgeInsets.only(top: 8),
            child: AppText(
              'Preview notice • for this app build',
              style: TextStyle(
                color: Color(0xFF737985),
                fontSize: 11,
                fontWeight: FontWeight.w600,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _PrivacySection extends StatelessWidget {
  final String title;
  final String body;

  const _PrivacySection({required this.title, required this.body});

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.only(top: 10),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: const Color(0xFFE6E0D4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          AppText(
            title,
            style: const TextStyle(
              color: kProfileNavy,
              fontSize: 14,
              fontWeight: FontWeight.w800,
            ),
          ),
          const SizedBox(height: 7),
          AppText(
            body,
            style: const TextStyle(
              color: Color(0xFF475569),
              fontSize: 12.5,
              height: 1.45,
            ),
          ),
        ],
      ),
    );
  }
}

class _QuickCard extends StatelessWidget {
  final IconData icon;
  final String label;
  final String? badgeText;
  final VoidCallback onTap;

  const _QuickCard({
    required this.icon,
    required this.label,
    required this.onTap,
    this.badgeText,
  });

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: GestureDetector(
        onTap: onTap,
        child: Container(
          height: 118,
          padding: const EdgeInsets.fromLTRB(11, 12, 10, 11),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(18),
            border: Border.all(color: const Color(0xFFE9E5DC)),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: const Color(0xFFF5F0E4),
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Icon(icon, color: kProfileNavy, size: 19),
                  ),
                  if (badgeText != null)
                    Container(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 6,
                        vertical: 3,
                      ),
                      decoration: BoxDecoration(
                        color: const Color(0xFFF5F0E4),
                        borderRadius: BorderRadius.circular(9),
                      ),
                      child: AppText(
                        badgeText!,
                        style: const TextStyle(
                          color: kProfileNavy,
                          fontSize: 10,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                    ),
                ],
              ),
              Row(
                children: [
                  Expanded(
                    child: AppText(
                      label,
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: const TextStyle(
                        fontSize: 11.5,
                        height: 1.2,
                        fontWeight: FontWeight.w700,
                        color: Color(0xFF1E293B),
                      ),
                    ),
                  ),
                  const Icon(
                    Icons.arrow_outward_rounded,
                    color: Color(0xFF94A3B8),
                    size: 14,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class LanguageSettingsScreen extends StatelessWidget {
  const LanguageSettingsScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        foregroundColor: kProfileNavy,
        title: const AppText(
          'Choose app language',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
      ),
      body: ValueListenableBuilder<Locale>(
        valueListenable: AppLanguageController.locale,
        builder: (context, locale, _) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            for (final language in AppLanguage.values)
              Card(
                color: Colors.white,
                child: ListTile(
                  leading: const Icon(
                    Icons.language_rounded,
                    color: kProfileGold,
                  ),
                  title: AppText(language.nativeName),
                  trailing: locale.languageCode == language.languageCode
                      ? const Icon(
                          Icons.check_circle_rounded,
                          color: kProfileNavy,
                        )
                      : const Icon(
                          Icons.circle_outlined,
                          color: Color(0xFF9AA1AA),
                        ),
                  onTap: () async {
                    try {
                      await AppLanguageController.setLanguage(language);
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(content: AppText('Language updated')),
                      );
                    } catch (_) {
                      if (!context.mounted) return;
                      ScaffoldMessenger.of(context).showSnackBar(
                        const SnackBar(
                          content: AppText(
                            'Could not save language. Please try again.',
                          ),
                        ),
                      );
                    }
                  },
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _ProfileSectionHeading extends StatelessWidget {
  final String title;
  final String detail;

  const _ProfileSectionHeading({required this.title, required this.detail});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        AppText(
          title,
          style: const TextStyle(
            color: kProfileNavy,
            fontSize: 11,
            fontWeight: FontWeight.w800,
            letterSpacing: 0.9,
          ),
        ),
        const SizedBox(height: 3),
        AppText(
          detail,
          style: const TextStyle(color: Color(0xFF737985), fontSize: 11.5),
        ),
      ],
    );
  }
}

class _MenuTile extends StatelessWidget {
  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  const _MenuTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 13, vertical: 4),
      leading: Container(
        width: 40,
        height: 40,
        decoration: BoxDecoration(
          color: const Color(0xFFF5F0E4),
          borderRadius: BorderRadius.circular(13),
        ),
        child: Icon(icon, color: kProfileNavy, size: 19),
      ),
      title: AppText(
        title,
        style: TextStyle(
          fontSize: 13,
          fontWeight: FontWeight.w700,
          color: kProfileNavy,
        ),
      ),
      subtitle: AppText(
        subtitle,
        style: const TextStyle(fontSize: 10.5, color: Color(0xFF737985)),
      ),
      trailing: const Icon(
        Icons.chevron_right_rounded,
        color: Color(0xFF9AA1AA),
        size: 20,
      ),
      onTap: onTap,
    );
  }
}

// ---------------------------------------------------------------------------
// 2. PROFILE DETAILS (EDIT) SCREEN
// ---------------------------------------------------------------------------
class ProfileDetailsScreen extends StatefulWidget {
  const ProfileDetailsScreen({super.key});

  @override
  State<ProfileDetailsScreen> createState() => _ProfileDetailsScreenState();
}

class _ProfileDetailsScreenState extends State<ProfileDetailsScreen> {
  final _formKey = GlobalKey<FormState>();
  late TextEditingController _firstCtrl;
  late TextEditingController _lastCtrl;
  late TextEditingController _mobileCtrl;
  late TextEditingController _emailCtrl;

  @override
  void initState() {
    super.initState();
    _firstCtrl = TextEditingController(text: AppState.firstName.value);
    _lastCtrl = TextEditingController(text: AppState.lastName.value);
    _mobileCtrl = TextEditingController(text: AppState.mobile.value);
    _emailCtrl = TextEditingController(text: AppState.email.value);
  }

  @override
  void dispose() {
    _firstCtrl.dispose();
    _lastCtrl.dispose();
    _mobileCtrl.dispose();
    _emailCtrl.dispose();
    super.dispose();
  }

  void _saveProfile() {
    if (!(_formKey.currentState?.validate() ?? false)) return;

    AppState.firstName.value = _firstCtrl.text.trim();
    AppState.lastName.value = _lastCtrl.text.trim();
    AppState.mobile.value = _mobileCtrl.text.trim();
    AppState.email.value = _emailCtrl.text.trim();
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: AppText('Profile updated successfully!')),
    );
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        elevation: 0,
        foregroundColor: kProfileNavy,
        title: const AppText(
          'Profile details',
          style: TextStyle(fontWeight: FontWeight.w700),
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(16),
              child: Container(
                padding: const EdgeInsets.all(20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(18),
                  border: Border.all(color: const Color(0xFFE6E0D4)),
                ),
                child: Form(
                  key: _formKey,
                  child: Column(
                    children: [
                      Stack(
                        alignment: Alignment.bottomRight,
                        children: [
                          Container(
                            width: 140,
                            height: 140,
                            decoration: BoxDecoration(
                              shape: BoxShape.circle,
                              border: Border.all(color: kProfileGold, width: 2),
                            ),
                            child: const Icon(
                              Icons.person_outline_rounded,
                              size: 82,
                              color: kProfileNavy,
                            ),
                          ),
                          CircleAvatar(
                            radius: 18,
                            backgroundColor: kProfileGold,
                            child: const Icon(
                              Icons.edit_outlined,
                              size: 18,
                              color: kProfileNavy,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      const AppText(
                        'Keep your contact details up to date',
                        style: TextStyle(
                          color: Color(0xFF64748B),
                          fontSize: 12.5,
                        ),
                      ),
                      const SizedBox(height: 24),
                      _buildField(
                        'First Name',
                        _firstCtrl,
                        validator: (value) =>
                            value == null || value.trim().isEmpty
                            ? AppTranslations.translate(
                                'Enter your first name',
                                AppLanguageController.locale.value,
                              )
                            : null,
                      ),
                      const SizedBox(height: 16),
                      _buildField(
                        'Last Name',
                        _lastCtrl,
                        validator: (value) =>
                            value == null || value.trim().isEmpty
                            ? AppTranslations.translate(
                                'Enter your last name',
                                AppLanguageController.locale.value,
                              )
                            : null,
                      ),
                      const SizedBox(height: 16),
                      _buildField(
                        'Mobile',
                        _mobileCtrl,
                        keyboardType: TextInputType.phone,
                        validator: (value) {
                          final mobile = value?.trim() ?? '';
                          return RegExp(r'^[6-9]\d{9}$').hasMatch(mobile)
                              ? null
                              : AppTranslations.translate(
                                  'Enter a valid 10-digit Indian mobile number',
                                  AppLanguageController.locale.value,
                                );
                        },
                      ),
                      const SizedBox(height: 16),
                      _buildField(
                        'Email',
                        _emailCtrl,
                        hint: 'Email (optional)',
                        keyboardType: TextInputType.emailAddress,
                        validator: (value) {
                          final email = value?.trim() ?? '';
                          if (email.isEmpty ||
                              RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
                                  .hasMatch(email)) {
                            return null;
                          }
                          return AppTranslations.translate(
                            'Enter a valid email address',
                            AppLanguageController.locale.value,
                          );
                        },
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
            child: SizedBox(
              width: double.infinity,
              height: 52,
              child: ElevatedButton(
                style: ElevatedButton.styleFrom(
                  backgroundColor: kPrimaryGreen,
                  foregroundColor: Colors.white,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(14),
                    side: const BorderSide(color: kProfileGold),
                  ),
                ),
                onPressed: _saveProfile,
                child: const AppText(
                  'Update profile',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.bold,
                    color: Colors.white,
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildField(
    String label,
    TextEditingController controller, {
    String? hint,
    TextInputType? keyboardType,
    String? Function(String?)? validator,
  }) {
    return TextFormField(
      controller: controller,
      keyboardType: keyboardType,
      validator: validator,
      textCapitalization: keyboardType == TextInputType.emailAddress
          ? TextCapitalization.none
          : TextCapitalization.words,
      decoration: InputDecoration(
        labelText: AppTranslations.translate(
          label,
          AppLanguageController.locale.value,
        ),
        hintText: hint == null
            ? null
            : AppTranslations.translate(
                hint,
                AppLanguageController.locale.value,
              ),
        floatingLabelBehavior: FloatingLabelBehavior.always,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(12)),
        enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: Color(0xFFCBD5E1)),
        ),
        focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: kProfileGold, width: 1.5),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 3. WALLET (LABOURMITRA MONEY) SCREEN
// ---------------------------------------------------------------------------
class WalletScreen extends StatefulWidget {
  const WalletScreen({super.key});

  @override
  State<WalletScreen> createState() => _WalletScreenState();
}

class _WalletScreenState extends State<WalletScreen> {
  final TextEditingController _amountCtrl = TextEditingController(
    text: 'Unavailable',
  );

  void _addMoney() {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: kSoftBg,
        title: const AppText('Wallet top-up unavailable'),
        content: const AppText(
          'Payments are not connected in this preview. No money has been charged or added.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const AppText('Close'),
          ),
        ],
      ),
    );
  }

  @override
  void dispose() {
    _amountCtrl.dispose();
    super.dispose();
  }

  void _showGiftCardDialog() {
    showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: kSoftBg,
        title: const AppText('Gift cards unavailable'),
        content: const AppText(
          'Gift card redemption is not connected in this preview.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context),
            child: const AppText('Close'),
          ),
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      body: SingleChildScrollView(
        child: Column(
          children: [
            // LabourMitra Money header
            Container(
              width: double.infinity,
              padding: const EdgeInsets.fromLTRB(16, 48, 16, 48),
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  colors: [kProfileNavy, Color(0xFF172554)],
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                ),
              ),
              child: Column(
                children: [
                  Row(
                    mainAxisAlignment: MainAxisAlignment.spaceBetween,
                    children: [
                      CircleAvatar(
                        backgroundColor: Colors.black26,
                        child: IconButton(
                          icon: const Icon(
                            Icons.chevron_left,
                            color: Colors.white,
                          ),
                          onPressed: () => Navigator.pop(context),
                        ),
                      ),
                      CircleAvatar(
                        backgroundColor: Colors.black26,
                        child: IconButton(
                          icon: const Icon(
                            Icons.help_outline,
                            color: Colors.white,
                          ),
                          onPressed: () => Navigator.push(
                            context,
                            MaterialPageRoute(
                              builder: (_) => const HelpSupportScreen(),
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 8),
                  const AppText(
                    'LabourMitra',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 18,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const AppText(
                    'MONEY',
                    style: TextStyle(
                      color: Colors.white,
                      fontSize: 38,
                      fontWeight: FontWeight.w900,
                      letterSpacing: 1.5,
                    ),
                  ),
                ],
              ),
            ),

            // Wallet Balance Card
            Transform.translate(
              offset: const Offset(0, -24),
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: Column(
                  children: [
                    Container(
                      padding: const EdgeInsets.all(20),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Column(
                        children: [
                          const Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                              AppText(
                                'Preview wallet balance ',
                                style: TextStyle(
                                  fontSize: 15,
                                  color: Colors.black87,
                                ),
                              ),
                              Icon(
                                Icons.info_outline,
                                size: 16,
                                color: Colors.grey,
                              ),
                            ],
                          ),
                          const SizedBox(height: 8),
                          ValueListenableBuilder<double>(
                            valueListenable: AppState.walletBalance,
                            builder: (context, bal, _) => AppText(
                              '₹${bal % 1 == 0 ? bal.toInt() : bal.toStringAsFixed(1)}',
                              style: const TextStyle(
                                color: kPrimaryGreen,
                                fontSize: 44,
                                fontWeight: FontWeight.w900,
                              ),
                            ),
                          ),
                          const SizedBox(height: 6),
                          const AppText(
                            'This display is not real money. Payments and booking checkout are not connected in this preview.',
                            textAlign: TextAlign.center,
                            style: TextStyle(
                              color: Color(0xFF64748B),
                              fontSize: 13,
                            ),
                          ),
                          const SizedBox(height: 16),
                          Container(
                            width: double.infinity,
                            padding: const EdgeInsets.symmetric(
                              horizontal: 16,
                              vertical: 14,
                            ),
                            decoration: BoxDecoration(
                              borderRadius: BorderRadius.circular(14),
                              border: Border.all(
                                color: kProfileGold.withValues(alpha: 0.6),
                              ),
                              gradient: const LinearGradient(
                                colors: [kProfileNavy, Color(0xFF172554)],
                              ),
                            ),
                            child: const Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                AppText(
                                  'Wallet top-ups unavailable',
                                  style: TextStyle(
                                    color: Colors.white,
                                    fontSize: 18,
                                    fontWeight: FontWeight.bold,
                                  ),
                                ),
                                AppText(
                                  'A payment provider is not connected',
                                  style: TextStyle(
                                    color: Colors.white70,
                                    fontSize: 13,
                                  ),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),

                    const SizedBox(height: 14),

                    // Add Money Card
                    Container(
                      padding: const EdgeInsets.all(18),
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(18),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          const AppText(
                            'Payment preview',
                            style: TextStyle(
                              fontSize: 17,
                              fontWeight: FontWeight.bold,
                            ),
                          ),
                          const SizedBox(height: 12),
                          TextField(
                            controller: _amountCtrl,
                            enabled: false,
                            keyboardType: TextInputType.number,
                            style: const TextStyle(
                              fontSize: 28,
                              fontWeight: FontWeight.bold,
                            ),
                            decoration: InputDecoration(
                              prefixText: '₹',
                              border: OutlineInputBorder(
                                borderRadius: BorderRadius.circular(12),
                              ),
                            ),
                          ),
                          const SizedBox(height: 8),
                          const AppText(
                            'No funds will be added. Payment setup is required to enable top-ups.',
                            style: TextStyle(
                              color: Color(0xFF64748B),
                              fontSize: 13,
                            ),
                          ),
                          const SizedBox(height: 14),
                          Row(
                            children: [250, 500, 1000].map((amt) {
                              return Expanded(
                                child: GestureDetector(
                                  onTap: null,
                                  child: Container(
                                    margin: const EdgeInsets.symmetric(
                                      horizontal: 4,
                                    ),
                                    padding: const EdgeInsets.symmetric(
                                      vertical: 12,
                                    ),
                                    decoration: BoxDecoration(
                                      color: Colors.white,
                                      borderRadius: BorderRadius.circular(10),
                                      border: Border.all(
                                        color: const Color(0xFFCBD5E1),
                                      ),
                                    ),
                                    child: Column(
                                      children: [
                                        AppText(
                                          '₹$amt',
                                          style: const TextStyle(
                                            fontWeight: FontWeight.bold,
                                            fontSize: 15,
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        Container(
                                          padding: const EdgeInsets.symmetric(
                                            horizontal: 6,
                                            vertical: 2,
                                          ),
                                          decoration: BoxDecoration(
                                            color: const Color(0xFFE7E9ED),
                                            borderRadius: BorderRadius.circular(
                                              4,
                                            ),
                                          ),
                                          child: AppText(
                                            'Unavailable',
                                            style: const TextStyle(
                                              color: Color(0xFF64748B),
                                              fontSize: 11,
                                            ),
                                          ),
                                        ),
                                      ],
                                    ),
                                  ),
                                ),
                              );
                            }).toList(),
                          ),
                          const SizedBox(height: 18),
                          SizedBox(
                            width: double.infinity,
                            height: 50,
                            child: ElevatedButton(
                              style: ElevatedButton.styleFrom(
                                backgroundColor: kPrimaryGreen,
                                shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12),
                                ),
                              ),
                              onPressed: _addMoney,
                              child: AppText(
                                'Payment setup required',
                                style: const TextStyle(
                                  color: Colors.white,
                                  fontWeight: FontWeight.bold,
                                  fontSize: 16,
                                ),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),

                    const SizedBox(height: 14),

                    // Claim Gift Card
                    Container(
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: ListTile(
                        leading: const Icon(
                          Icons.card_giftcard,
                          color: kPrimaryGreen,
                          size: 30,
                        ),
                        title: const AppText(
                          'Gift card redemption',
                          style: TextStyle(fontWeight: FontWeight.bold),
                        ),
                        subtitle: const AppText(
                          'Not available in this preview',
                        ),
                        trailing: const Icon(Icons.chevron_right),
                        onTap: _showGiftCardDialog,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 4. MY BOOKINGS SCREEN
// ---------------------------------------------------------------------------
class MyBookingsScreen extends StatefulWidget {
  const MyBookingsScreen({super.key});

  @override
  State<MyBookingsScreen> createState() => _MyBookingsScreenState();
}

class _MyBookingsScreenState extends State<MyBookingsScreen> {
  bool _showUpcoming = true;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        elevation: 0,
        foregroundColor: kProfileNavy,
        title: const AppText(
          'My Bookings',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
        actions: [
          Padding(
            padding: const EdgeInsets.only(right: 12),
            child: OutlinedButton.icon(
              style: OutlinedButton.styleFrom(
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(20),
                ),
                side: const BorderSide(color: kProfileGold),
              ),
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const HelpSupportScreen()),
              ),
              icon: const Icon(
                Icons.support_agent,
                size: 18,
                color: kProfileNavy,
              ),
              label: const AppText(
                'Help',
                style: TextStyle(color: kProfileNavy),
              ),
            ),
          ),
        ],
      ),
      body: Column(
        children: [
          // Toggle Tabs
          Container(
            margin: const EdgeInsets.all(16),
            padding: const EdgeInsets.all(4),
            decoration: BoxDecoration(
              color: Colors.white,
              border: Border.all(color: const Color(0xFFE6E0D4)),
              borderRadius: BorderRadius.circular(30),
            ),
            child: Row(
              children: [
                Expanded(
                  child: GestureDetector(
                    onTap: () => setState(() => _showUpcoming = true),
                    child: Container(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      decoration: BoxDecoration(
                        color: _showUpcoming
                            ? kProfileNavy
                            : Colors.transparent,
                        borderRadius: BorderRadius.circular(26),
                      ),
                      child: AppText(
                        'Upcoming',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          color: _showUpcoming ? Colors.white : kProfileNavy,
                        ),
                      ),
                    ),
                  ),
                ),
                Expanded(
                  child: GestureDetector(
                    onTap: () => setState(() => _showUpcoming = false),
                    child: Container(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      decoration: BoxDecoration(
                        color: !_showUpcoming
                            ? kProfileNavy
                            : Colors.transparent,
                        borderRadius: BorderRadius.circular(26),
                      ),
                      child: AppText(
                        'Previous',
                        textAlign: TextAlign.center,
                        style: TextStyle(
                          fontWeight: FontWeight.bold,
                          color: !_showUpcoming ? Colors.white : kProfileNavy,
                        ),
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),

          Expanded(
            child: ValueListenableBuilder<List<dynamic>>(
              valueListenable: _showUpcoming
                  ? AppState.upcomingBookings
                  : AppState.previousBookings,
              builder: (context, list, _) {
                if (list.isEmpty) {
                  return Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        Icon(
                          Icons.event_available_rounded,
                          size: 110,
                          color: kProfileGold.withValues(alpha: 0.7),
                        ),
                        const SizedBox(height: 16),
                        const AppText(
                          'No bookings found',
                          style: TextStyle(
                            color: Color(0xFF64748B),
                            fontSize: 16,
                          ),
                        ),
                      ],
                    ),
                  );
                }
                return ListView.builder(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  itemCount: list.length,
                  itemBuilder: (context, i) {
                    final item = list[i];
                    return Card(
                      margin: const EdgeInsets.only(bottom: 12),
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                      ),
                      child: ListTile(
                        leading: const CircleAvatar(
                          backgroundColor: Color(0xFFFDF8EC),
                          child: Icon(
                            Icons.cleaning_services,
                            color: kProfileNavy,
                          ),
                        ),
                        title: AppText(
                          item['title'] ?? '',
                          style: const TextStyle(fontWeight: FontWeight.bold),
                        ),
                        subtitle: AppText(
                          '${item['date']} • ${item['status']}',
                        ),
                        trailing: AppText(
                          item['price'] ?? '',
                          style: const TextStyle(
                            fontWeight: FontWeight.bold,
                            color: kPrimaryGreen,
                          ),
                        ),
                      ),
                    );
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 5. HELP & SUPPORT SCREEN
// ---------------------------------------------------------------------------
class HelpSupportScreen extends StatelessWidget {
  const HelpSupportScreen({super.key});

  final List<dynamic> _topics = const [
    {
      'title': 'Booking',
      'subtitle': 'View your saved preview requests',
      'faq': 'Bookings in this preview are stored only in app memory. They are not sent to workers, and rescheduling or cancellation is not connected.',
    },
    {
      'title': 'Account',
      'subtitle': 'Profile details and saved addresses',
      'faq': 'Profile and address details are temporary preview data. Account login and cloud sync are not connected.',
    },
    {
      'title': 'Payments',
      'subtitle': 'Payment setup information',
      'faq': 'No payment gateway is connected. This preview does not charge money, issue refunds, or provide real wallet credits.',
    },
    {
      'title': 'Service quality',
      'subtitle': 'Preview limitations',
      'faq': 'No worker is dispatched in this preview, so visit reports and service-quality investigations are not available.',
    },
    {
      'title': 'Safety',
      'subtitle': 'Security and safety-related concerns',
      'faq': 'There is no LabourMitra emergency response team connected. In an emergency, contact local emergency services directly by calling 112.',
    },
  ];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        elevation: 0,
        foregroundColor: kProfileNavy,
        title: const AppText(
          'Help & support',
          style: TextStyle(fontWeight: FontWeight.w800),
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(16),
              children: [
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(18),
                    border: Border.all(color: const Color(0xFFE6E0D4)),
                  ),
                  child: const Row(
                    children: [
                      Icon(
                        Icons.receipt_long_outlined,
                        color: kProfileGold,
                        size: 25,
                      ),
                      SizedBox(width: 12),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            AppText(
                              'Refund activity',
                              style: TextStyle(
                                color: kProfileNavy,
                                fontSize: 16,
                                fontWeight: FontWeight.w800,
                              ),
                            ),
                            SizedBox(height: 4),
                            AppText(
                              'Payments and refunds are not connected in this preview.',
                              style: TextStyle(
                                color: Color(0xFF64748B),
                                fontSize: 12.5,
                                height: 1.35,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 28),
                const AppText(
                  'Browse all help topics',
                  style: TextStyle(
                    color: kProfileNavy,
                    fontSize: 18,
                    fontWeight: FontWeight.w800,
                  ),
                ),
                const SizedBox(height: 14),
                ..._topics.map(
                  (t) => Container(
                    margin: const EdgeInsets.only(bottom: 12),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      border: Border.all(color: const Color(0xFFE6E0D4)),
                      borderRadius: BorderRadius.circular(16),
                    ),
                    child: ListTile(
                      title: AppText(
                        t['title']!,
                        style: const TextStyle(
                          color: kProfileNavy,
                          fontWeight: FontWeight.w800,
                          fontSize: 14.5,
                        ),
                      ),
                      subtitle: AppText(
                        t['subtitle']!,
                        style: const TextStyle(
                          color: Color(0xFF64748B),
                          fontSize: 12,
                        ),
                      ),
                      trailing: const Icon(
                        Icons.chevron_right_rounded,
                        color: kProfileGold,
                      ),
                      onTap: () {
                        showModalBottomSheet(
                          context: context,
                          backgroundColor: kSoftBg,
                          shape: const RoundedRectangleBorder(
                            borderRadius: BorderRadius.vertical(
                              top: Radius.circular(20),
                            ),
                          ),
                          builder: (_) => Padding(
                            padding: const EdgeInsets.all(20),
                            child: Column(
                              mainAxisSize: MainAxisSize.min,
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                AppText(
                                  t['title']!,
                                  style: const TextStyle(
                                    color: kProfileNavy,
                                    fontSize: 18,
                                    fontWeight: FontWeight.w800,
                                  ),
                                ),
                                const SizedBox(height: 10),
                                AppText(
                                  t['faq']!,
                                  style: const TextStyle(
                                    color: Color(0xFF475569),
                                    fontSize: 14,
                                    height: 1.4,
                                  ),
                                ),
                                const SizedBox(height: 18),
                                SizedBox(
                                  width: double.infinity,
                                  child: ElevatedButton(
                                    style: ElevatedButton.styleFrom(
                                      backgroundColor: kProfileNavy,
                                      foregroundColor: Colors.white,
                                      shape: RoundedRectangleBorder(
                                        borderRadius: BorderRadius.circular(12),
                                        side: const BorderSide(
                                          color: kProfileGold,
                                        ),
                                      ),
                                    ),
                                    onPressed: () {
                                      Navigator.pop(context);
                                      Navigator.push(
                                        context,
                                        MaterialPageRoute(
                                          builder: (_) =>
                                              const InteractiveAssistantScreen(),
                                        ),
                                      );
                                    },
                                    child: const AppText(
                                      'Chat with Assistant',
                                      style: TextStyle(color: Colors.white),
                                    ),
                                  ),
                                ),
                              ],
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ),
              ],
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const AppText(
                  'This automated guide can explain the app preview. It is not connected to a support team.',
                  style: TextStyle(color: Color(0xFF64748B), fontSize: 13),
                ),
                const SizedBox(height: 8),
                SizedBox(
                  width: double.infinity,
                  height: 52,
                  child: ElevatedButton(
                    style: ElevatedButton.styleFrom(
                      backgroundColor: kProfileNavy,
                      foregroundColor: Colors.white,
                      shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14),
                        side: const BorderSide(color: kProfileGold),
                      ),
                    ),
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => const InteractiveAssistantScreen(),
                      ),
                    ),
                    child: const AppText(
                      'Open automated guide',
                      style: TextStyle(
                        fontSize: 16,
                        fontWeight: FontWeight.bold,
                        color: Colors.white,
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// 6. INTERACTIVE ASSISTANT (CHATBOT) SCREEN
// ---------------------------------------------------------------------------
class InteractiveAssistantScreen extends StatefulWidget {
  const InteractiveAssistantScreen({super.key});

  @override
  State<InteractiveAssistantScreen> createState() =>
      _InteractiveAssistantScreenState();
}

class _InteractiveAssistantScreenState
    extends State<InteractiveAssistantScreen> {
  final TextEditingController _msgCtrl = TextEditingController();
  final List<dynamic> _messages = [];

  @override
  void initState() {
    super.initState();
    _messages.add({
      'isBot': true,
      'text':
          'Hi ${AppState.fullName}! I’m Mitra, an automated guide for this app preview. I can explain the screens, but I’m not connected to a support team.',
      'time': 'Now',
    });
  }

  void _sendMessage(String text) {
    final clean = text.trim();
    if (clean.isEmpty) return;
    setState(() {
      _messages.add({'isBot': false, 'text': clean, 'time': 'Now'});
      _msgCtrl.clear();
    });

    // Simple instant bot response
    Future.delayed(const Duration(milliseconds: 350), () {
      String reply =
          'I’m an automated guide and can’t contact a support team. This preview has no live customer support.';
      final lower = clean.toLowerCase();
      if (lower.contains('booking')) {
        reply =
            'You have ${AppState.upcomingBookings.value.length} saved preview booking(s). They are stored in app memory only and are not sent to a worker.';
      } else if (lower.contains('payment') || lower.contains('refund')) {
        reply = 'Payments and refunds are not connected. The wallet balance is only a preview value; no real money is charged or credited.';
      } else if (lower.contains('safety') || lower.contains('issue')) {
        reply = 'This preview has no live safety team. For an emergency, contact local emergency services directly by calling 112.';
      } else if (lower.contains('account')) {
        reply = 'Profile details and saved addresses can be edited in this app session. Account sign-in and cloud sync are not connected.';
      }
      if (!mounted) return;
      setState(() {
        _messages.add({'isBot': true, 'text': reply, 'time': 'Now'});
      });
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: kSoftBg,
      appBar: AppBar(
        backgroundColor: kSoftBg,
        elevation: 0.5,
        foregroundColor: kProfileNavy,
        title: const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            AppText(
              'Mitra Interactive Assistant',
              style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
            ),
            AppText(
              'Automated preview guide • no live support',
              style: TextStyle(fontSize: 12, color: Color(0xFF64748B)),
            ),
          ],
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView(
              padding: const EdgeInsets.all(14),
              children: [
                const Center(
                  child: Padding(
                    padding: EdgeInsets.only(bottom: 12),
                    child: AppText(
                      'Today',
                      style: TextStyle(color: Color(0xFF64748B)),
                    ),
                  ),
                ),
                ..._messages.map((m) {
                  final isBot = m['isBot'] as bool;
                  return Align(
                    alignment: isBot
                        ? Alignment.centerLeft
                        : Alignment.centerRight,
                    child: Container(
                      margin: const EdgeInsets.only(bottom: 10),
                      padding: const EdgeInsets.all(12),
                      constraints: BoxConstraints(
                        maxWidth: MediaQuery.of(context).size.width * 0.82,
                      ),
                      decoration: BoxDecoration(
                        color: isBot ? const Color(0xFFFDF8EC) : kProfileNavy,
                        borderRadius: BorderRadius.circular(14),
                        border: isBot
                            ? Border.all(color: const Color(0xFFE6E0D4))
                            : null,
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (isBot)
                            const AppText(
                              'Mitra',
                              style: TextStyle(
                                color: kPrimaryGreen,
                                fontWeight: FontWeight.bold,
                                fontSize: 12,
                              ),
                            ),
                          AppText(
                            m['text'],
                            style: TextStyle(
                              color: isBot ? Colors.black87 : Colors.white,
                              fontSize: 14,
                            ),
                          ),
                        ],
                      ),
                    ),
                  );
                }),
                const SizedBox(height: 6),
                // Quick Action Menu Card
                Container(
                  decoration: BoxDecoration(
                    color: Colors.white,
                    border: Border.all(color: const Color(0xFFE6E0D4)),
                    borderRadius: BorderRadius.circular(14),
                  ),
                  child: Column(
                    children: [
                      _QuickChatTile(
                        title: 'Saved preview bookings',
                        subtitle: 'View requests stored in this app session',
                        onTap: () => _sendMessage('Manage My Booking'),
                      ),
                      const Divider(height: 1),
                      _QuickChatTile(
                        title: 'Payments',
                        subtitle: 'Payment gateway is not connected',
                        onTap: () => _sendMessage('Payments & Refunds'),
                      ),
                      const Divider(height: 1),
                      _QuickChatTile(
                        title: 'Safety information',
                        subtitle: 'Emergency services: call 112',
                        onTap: () => _sendMessage('Report an Issue / Safety'),
                      ),
                      const Divider(height: 1),
                      _QuickChatTile(
                        title: 'My Account & Help Centre',
                        subtitle: 'Personal details, addresses, FAQs',
                        onTap: () => _sendMessage('My Account & Help Centre'),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          // Input Bar
          Container(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 16),
            decoration: const BoxDecoration(
              color: Colors.white,
              border: Border(top: BorderSide(color: Color(0xFFE6E0D4))),
            ),
            child: Row(
              children: [
                Expanded(
                  child: TextField(
                    controller: _msgCtrl,
                    decoration: InputDecoration(
                      hintText: AppTranslations.translate(
                        'Type your message here...',
                        AppLanguageController.locale.value,
                      ),
                      contentPadding: const EdgeInsets.symmetric(
                        horizontal: 16,
                        vertical: 10,
                      ),
                      border: OutlineInputBorder(
                        borderRadius: BorderRadius.circular(24),
                        borderSide: const BorderSide(color: Color(0xFFCBD5E1)),
                      ),
                    ),
                    onSubmitted: _sendMessage,
                  ),
                ),
                const SizedBox(width: 8),
                CircleAvatar(
                  backgroundColor: kPrimaryGreen,
                  child: IconButton(
                    icon: const Icon(Icons.send, color: Colors.white, size: 20),
                    onPressed: () => _sendMessage(_msgCtrl.text),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _QuickChatTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final VoidCallback onTap;

  const _QuickChatTile({
    required this.title,
    required this.subtitle,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return ListTile(
      title: AppText(
        title,
        style: const TextStyle(
          color: kProfileNavy,
          fontWeight: FontWeight.w700,
        ),
      ),
      subtitle: AppText(
        subtitle,
        style: const TextStyle(fontSize: 12, color: Color(0xFF64748B)),
      ),
      trailing: const Icon(
        Icons.arrow_forward_rounded,
        color: kProfileGold,
        size: 18,
      ),
      onTap: onTap,
    );
  }
}
