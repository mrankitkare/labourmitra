import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

enum AppLanguage {
  english('en', 'English'),
  hindi('hi', 'हिन्दी'),
  marathi('mr', 'मराठी');

  const AppLanguage(this.languageCode, this.nativeName);

  final String languageCode;
  final String nativeName;

  Locale get locale => Locale(languageCode);
}

class AppLanguageController {
  static const _preferenceKey = 'app_language';
  static final ValueNotifier<Locale> locale = ValueNotifier(const Locale('en'));

  static Future<void> load() async {
    final preferences = await SharedPreferences.getInstance();
    final code = preferences.getString(_preferenceKey) ?? 'en';
    locale.value = Locale(
      AppLanguage.values.any((language) => language.languageCode == code)
          ? code
          : 'en',
    );
  }

  static Future<void> setLanguage(AppLanguage language) async {
    final preferences = await SharedPreferences.getInstance();
    await preferences.setString(_preferenceKey, language.languageCode);
    locale.value = language.locale;
  }

  static AppLanguage get currentLanguage => AppLanguage.values.firstWhere(
    (language) => language.languageCode == locale.value.languageCode,
    orElse: () => AppLanguage.english,
  );
}

class AppText extends StatelessWidget {
  const AppText(
    this.data, {
    super.key,
    this.style,
    this.textAlign,
    this.maxLines,
    this.overflow,
    this.softWrap,
    this.semanticsLabel,
  });

  final String data;
  final TextStyle? style;
  final TextAlign? textAlign;
  final int? maxLines;
  final TextOverflow? overflow;
  final bool? softWrap;
  final String? semanticsLabel;

  @override
  Widget build(BuildContext context) {
    return ValueListenableBuilder<Locale>(
      valueListenable: AppLanguageController.locale,
      builder: (context, locale, _) => Text(
        AppTranslations.translate(data, locale),
        style: style,
        textAlign: textAlign,
        maxLines: maxLines,
        overflow: overflow,
        softWrap: softWrap,
        semanticsLabel: semanticsLabel,
      ),
    );
  }
}

class AppTranslations {
  static const Map<String, Map<String, String>> _translations = {
    'hi': {
      'Home': 'होम',
      'My Bookings': 'मेरी बुकिंग',
      'Profile': 'प्रोफ़ाइल',
      'Location': 'स्थान',
      'Service areas': 'सेवा क्षेत्र',
      'One Expert who can do it all': 'एक ही जगह पर आपकी सभी सेवाएँ',
      'MADE FOR LOCAL HOME SERVICES': 'स्थानीय घरेलू सेवाओं के लिए',
      'A clearer way to plan home services':
          'घरेलू सेवाओं की योजना बनाने का आसान तरीका',
      'Review the\nestimate': 'अनुमान देखें',
      'Choose your\npreferred slot': 'अपना पसंदीदा समय चुनें',
      'Adjust crew\nand add-ons': 'टीम और अतिरिक्त सेवाएँ चुनें',
      'LM  LabourMitra': 'LM  LabourMitra',
      'Elevating\neveryday living': 'हर दिन को बेहतर बनाएँ',
      'Browse home & site services and review your estimate':
          'घर और साइट की सेवाएँ देखें और अनुमान जाँचें',
      'Choose service location': 'सेवा का स्थान चुनें',
      'Use Current Location (Auto Fetch)': 'वर्तमान स्थान इस्तेमाल करें',
      'Or enter address manually': 'या पता स्वयं दर्ज करें',
      'House / plot / colony / city': 'मकान / प्लॉट / कॉलोनी / शहर',
      'Confirm Location': 'स्थान की पुष्टि करें',
      'Emergency SOS': 'आपातकालीन सहायता',
      'Emergency SOS & 112 Police': 'आपातकालीन सहायता और 112',
      'Dial 112. This preview cannot alert a LabourMitra safety team.': '112 पर कॉल करें। इस ऐप से LabourMitra सुरक्षा टीम को सूचना नहीं जाती।',
      'SOS': 'SOS',
      'Call 112': '112 पर कॉल करें',
      'Alert admin': 'एडमिन को सूचना दें',
      'Admin alert is not configured.': 'एडमिन अलर्ट सेट नहीं है।',
      'No admin contact is configured. This opens a text message so you can choose the official admin contact and send it yourself.': 'एडमिन का संपर्क सेट नहीं है। संदेश ऐप खुलेगा; आधिकारिक एडमिन चुनकर संदेश स्वयं भेजें।',
      'Your message includes this booking reference and service address. Review it before sending.':
          'संदेश में बुकिंग नंबर और सेवा का पता होगा। भेजने से पहले जाँचें।',
      'Prepare admin message': 'एडमिन संदेश तैयार करें',
      'Cancel': 'रद्द करें',
      'Close': 'बंद करें',
      'Call emergency services only if you need urgent help.':
          'तत्काल सहायता की ज़रूरत हो तभी आपातकालीन सेवा को कॉल करें।',
      'Emergency help': 'आपातकालीन सहायता',
      'Payments are not connected in this preview. No support ticket was sent.': 'इस पूर्वावलोकन में भुगतान सेवा जुड़ी नहीं है। कोई सहायता अनुरोध नहीं भेजा गया।',
      'Live support is not available in this preview.':
          'इस पूर्वावलोकन में लाइव सहायता उपलब्ध नहीं है।',
      'Request saved on this device (demo)':
          'बुकिंग अनुरोध इस डिवाइस पर सेव है',
      'Saved locally • demo': 'डिवाइस पर सेव • पूर्वावलोकन',
      'Please enter your name.': 'कृपया अपना नाम दर्ज करें।',
      'Update Name': 'नाम अपडेट करें',
      'Enter your name': 'अपना नाम दर्ज करें',
      'Save': 'सेव करें',
      'Preview app: requests stay on this device and are not sent to a service provider.': 'पूर्वावलोकन: अनुरोध इसी डिवाइस पर रहता है और सेवा प्रदाता को नहीं भेजा जाता।',
      'Select shift mode': 'शिफ्ट चुनें',
      'Optional add-ons (per day)': 'वैकल्पिक अतिरिक्त सेवाएँ (प्रति दिन)',
      'Site instructions (optional)': 'कार्यस्थल निर्देश (वैकल्पिक)',
      'Add gate code, floor, parking info, or work notes...':
          'गेट कोड, मंज़िल, पार्किंग या काम के निर्देश लिखें...',
      'Live Estimate Breakdown': 'अनुमान का विवरण',
      'Estimated Payable': 'अनुमानित कुल राशि',
      'Arrival slot': 'आने का समय',
      'Select date': 'तारीख चुनें',
      'Choose English, Hindi, or Marathi': 'अंग्रेज़ी, हिंदी या मराठी चुनें',
      'Choose booking date': 'बुकिंग की तारीख चुनें',
      'Requested date only; availability must be confirmed by the service provider.':
          'यह अनुरोधित तारीख है; सेवा प्रदाता से उपलब्धता की पुष्टि आवश्यक है।',
      'Booking Summary': 'बुकिंग का सारांश',
      'Check your service request and estimate before saving it on this device.':
          'डिवाइस पर सेव करने से पहले अनुरोध और अनुमान जाँचें।',
      'Service:': 'सेवा:',
      'Provider: not assigned in this demo': 'सेवा प्रदाता अभी तय नहीं है',
      'Shift & Duration:': 'शिफ्ट और अवधि:',
      'Arrival Slot:': 'आने का समय:',
      'Address:': 'पता:',
      'Provider verification': 'सेवा प्रदाता की जाँच',
      'Not available in preview': 'पूर्वावलोकन में उपलब्ध नहीं',
      'Estimate • no payment taken': 'अनुमान • कोई भुगतान नहीं लिया गया',
      'Request saved on this device. No provider was contacted and no payment was taken.': 'अनुरोध इस डिवाइस पर सेव हुआ। किसी प्रदाता से संपर्क या भुगतान नहीं हुआ।',
      'Confirm Booking': 'बुकिंग की पुष्टि करें',
      'On-time arrival': 'समय पर आगमन',
      'Transparent pricing': 'पारदर्शी कीमत',
      'Flexible slot change': 'समय बदलने की सुविधा',
      'No service requests yet': 'अभी कोई सेवा अनुरोध नहीं',
      'Choose a service to create a request preview. In this demo, it stays on this device and is not sent to a provider.': 'सेवा चुनकर अनुरोध बनाएँ। यह पूर्वावलोकन केवल इसी डिवाइस पर रहेगा, प्रदाता को नहीं भेजा जाएगा।',
      'Explore services': 'सेवाएँ देखें',
      'Estimate only • no payment taken': 'केवल अनुमान • भुगतान नहीं लिया गया',
      'No add-ons': 'कोई अतिरिक्त सेवा नहीं',
      'Saved addresses': 'सेव किए पते',
      'Select or manage a service location':
          'सेवा का पता चुनें या प्रबंधित करें',
      'About LabourMitra': 'LabourMitra के बारे में',
      'How we bring trusted help closer': 'घरेलू सेवाओं को आसान बनाएँ',
      'Legal & privacy': 'कानूनी जानकारी और गोपनीयता',
      'Read how this preview handles your data':
          'जानें कि यह पूर्वावलोकन आपके डेटा का उपयोग कैसे करता है',
      'Sign out': 'साइन आउट',
      'Sign-in is not enabled in this preview':
          'इस पूर्वावलोकन में साइन-इन उपलब्ध नहीं है',
      'Saved Addresses': 'सेव किए पते',
      'Choose an address to use in your preview booking requests.':
          'पूर्वावलोकन बुकिंग के लिए पता चुनें।',
      'No saved addresses yet. Add one below to make future bookings quicker.': 'अभी कोई पता सेव नहीं है। भविष्य की बुकिंग आसान करने के लिए पता जोड़ें।',
      'Current service address': 'वर्तमान सेवा पता',
      'Service address updated.': 'सेवा का पता अपडेट हुआ।',
      'Enter an address to save it.': 'सेव करने के लिए पता दर्ज करें।',
      'Address saved.': 'पता सेव हुआ।',
      'Add new address...': 'नया पता जोड़ें...',
      'Add': 'जोड़ें',
      'Sign-in is unavailable': 'साइन-इन उपलब्ध नहीं है',
      'This preview has no account sign-in, so there is no session to end.': 'इस पूर्वावलोकन में खाता साइन-इन नहीं है, इसलिए समाप्त करने के लिए कोई सत्र नहीं है।',
      'Privacy & data use': 'गोपनीयता और डेटा उपयोग',
      'This is a demo preview, not a production service. This notice describes what this app build currently does.': 'यह ऐप का पूर्वावलोकन है, वास्तविक सेवा नहीं। यह सूचना बताती है कि ऐप का यह संस्करण क्या करता है।',
      'Information used in this preview':
          'इस पूर्वावलोकन में उपयोग की गई जानकारी',
      'Profile details, service addresses, booking choices, and local preview booking summaries are stored on this device. If you sign in, your password is sent to the configured LabourMitra backend for authentication; this app does not save it. Your backend session cookie is stored on this device. Local preview bookings are not sent to workers.': 'प्रोफ़ाइल विवरण, सेवा पते, बुकिंग विकल्प और पूर्वावलोकन बुकिंग का सारांश इस डिवाइस पर सेव रहता है। साइन इन करने पर पासवर्ड प्रमाणीकरण के लिए LabourMitra बैकएंड को भेजा जाता है, ऐप उसे सेव नहीं करता। बैकएंड सेशन कुकी डिवाइस पर सेव होती है। स्थानीय पूर्वावलोकन बुकिंग कर्मचारियों को नहीं भेजी जाती।',
      'Calls and emergency actions': 'कॉल और आपातकालीन विकल्प',
      'The app requests device location only after you tap “Use Current Location”. Your device asks for permission. The resulting address is saved locally if you confirm it; this build does not send your coordinates to a LabourMitra server. You can deny or revoke location permission in your device settings.': '“वर्तमान स्थान इस्तेमाल करें” दबाने पर ही ऐप स्थान की अनुमति माँगता है। अनुमति आपका डिवाइस माँगेगा। पुष्टि करने पर मिला पता इसी डिवाइस पर सेव होता है; निर्देशांक LabourMitra सर्वर पर नहीं भेजे जाते। आप डिवाइस सेटिंग्स में स्थान अनुमति रोक या वापस ले सकते हैं।',
      'If you tap “Call 112”, the app asks your device to open its phone/dialer app. It does not place the call automatically and does not send an SOS alert to a LabourMitra safety team.': '“112 पर कॉल करें” चुनने पर डिवाइस का फोन ऐप खुलेगा। ऐप अपने आप कॉल नहीं करता और LabourMitra सुरक्षा टीम को SOS नहीं भेजता।',
      'Payments': 'भुगतान',
      'No payment gateway is connected in this preview. Wallet amounts and on-screen estimates are not real money; no payment is charged and no real wallet funds are credited.': 'इस पूर्वावलोकन में भुगतान सेवा जुड़ी नहीं है। वॉलेट और अनुमान वास्तविक धन नहीं हैं; कोई भुगतान या वास्तविक क्रेडिट नहीं होता।',
      'Sharing and analytics': 'डेटा साझा करना और विश्लेषण',
      'When you sign in, this app connects to the configured LabourMitra backend for account authentication and booking/status requests. This build has no advertising SDK or analytics service. Location permission and phone calls are handled through your device operating system when you choose those actions.': 'साइन इन करने पर यह ऐप खाता प्रमाणीकरण और बुकिंग/स्थिति अनुरोधों के लिए LabourMitra बैकएंड से जुड़ता है। इस संस्करण में विज्ञापन SDK या विश्लेषण सेवा नहीं है। स्थान अनुमति और फोन कॉल आपके चुनने पर डिवाइस के माध्यम से चलते हैं।',
      'Storage and deletion': 'संग्रहण और हटाना',
      'Profile and local preview data and the backend session cookie are stored on this device. Your password is not stored. Sign out removes the saved session cookie; clearing app storage also removes locally saved data. Account deletion and data export are not available in this app.': 'प्रोफ़ाइल, स्थानीय पूर्वावलोकन डेटा और बैकएंड सेशन कुकी इस डिवाइस पर सेव होते हैं। पासवर्ड सेव नहीं होता। साइन आउट करने पर सेशन कुकी हट जाती है; ऐप स्टोरेज साफ़ करने से स्थानीय डेटा भी हटता है। इस ऐप में खाता हटाने और डेटा निर्यात की सुविधा उपलब्ध नहीं है।',
      'Before a public launch': 'सार्वजनिक लॉन्च से पहले',
      'This is a plain-language preview notice, not legal advice or a complete production privacy policy. Before public release, the app owner must confirm actual data flows and add the responsible business identity, contact details, service providers, retention periods, user rights, and applicable legal terms.': 'यह सरल भाषा में पूर्वावलोकन सूचना है, कानूनी सलाह या पूर्ण उत्पादन गोपनीयता नीति नहीं। सार्वजनिक लॉन्च से पहले ऐप मालिक को डेटा प्रवाह, व्यवसाय की पहचान, संपर्क, सेवा प्रदाता, डेटा अवधि, उपयोगकर्ता अधिकार और लागू शर्तें जोड़नी होंगी।',
      'Preview notice • for this app build':
          'पूर्वावलोकन सूचना • इस ऐप संस्करण के लिए',
      'YOUR LABOURMITRA ACCOUNT': 'आपका LABOURMITRA खाता',
      'Home services, bookings and payments in one place':
          'घरेलू सेवाएँ और बुकिंग एक ही जगह',
      'LabourMitra Pass: 3 Visits for ₹165 coming soon!':
          'LabourMitra पास: ₹165 में 3 विज़िट जल्द!',
      'MITRA PASS  ·  COMING SOON': 'MITRA PASS  ·  जल्द आ रहा है',
      '3 visits for ₹165': '₹165 में 3 विज़िट',
      'A little more value for repeat jobs': 'बार-बार के काम पर बेहतर बचत',
      'My bookings': 'मेरी बुकिंग',
      'Mitra Money': 'Mitra वॉलेट',
      'Help & support': 'सहायता',
      'AT A GLANCE': 'एक नज़र में',
      'Your everyday essentials': 'आपकी ज़रूरी जानकारी',
      'ACCOUNT & PREFERENCES': 'खाता और पसंद',
      'Places, information and privacy': 'पते, जानकारी और गोपनीयता',
      'LABOURMITRA  ·  VERSION 1.0.0': 'LABOURMITRA  ·  संस्करण 1.0.0',
      'Profile details': 'प्रोफ़ाइल विवरण',
      'Keep your contact details up to date': 'अपनी संपर्क जानकारी अपडेट रखें',
      'First Name': 'पहला नाम',
      'Last Name': 'उपनाम',
      'Mobile': 'मोबाइल',
      'Email': 'ईमेल',
      'Email (optional)': 'ईमेल (वैकल्पिक)',
      'Enter your first name': 'अपना पहला नाम दर्ज करें',
      'Enter your last name': 'अपना उपनाम दर्ज करें',
      'Enter a valid 10-digit Indian mobile number':
          'सही 10 अंकों का भारतीय मोबाइल नंबर दर्ज करें',
      'Enter a valid email address': 'सही ईमेल पता दर्ज करें',
      'Update profile': 'प्रोफ़ाइल अपडेट करें',
      'Profile updated successfully!': 'प्रोफ़ाइल सफलतापूर्वक अपडेट हुई!',
      'Wallet top-up unavailable': 'वॉलेट में राशि जोड़ना उपलब्ध नहीं',
      'Payments are not connected in this preview. No money has been charged or added.': 'इस पूर्वावलोकन में भुगतान जुड़ा नहीं है। कोई राशि ली या जोड़ी नहीं गई।',
      'Gift cards unavailable': 'गिफ्ट कार्ड उपलब्ध नहीं',
      'Gift card redemption is not connected in this preview.':
          'इस पूर्वावलोकन में गिफ्ट कार्ड रिडीम करना जुड़ा नहीं है।',
      'LabourMitra': 'LabourMitra',
      'MONEY': 'वॉलेट',
      'Preview wallet balance': 'पूर्वावलोकन वॉलेट राशि',
      'This display is not real money. Payments and booking checkout are not connected in this preview.': 'यह वास्तविक धन नहीं है। भुगतान और बुकिंग चेकआउट इस पूर्वावलोकन में जुड़े नहीं हैं।',
      'Wallet top-ups unavailable': 'वॉलेट में राशि जोड़ना उपलब्ध नहीं',
      'A payment provider is not connected': 'भुगतान सेवा जुड़ी नहीं है',
      'Payment preview': 'भुगतान पूर्वावलोकन',
      'No funds will be added. Payment setup is required to enable top-ups.': 'कोई राशि नहीं जोड़ी जाएगी। राशि जोड़ने के लिए भुगतान सेवा सेटअप आवश्यक है।',
      'Unavailable': 'उपलब्ध नहीं',
      'Payment setup required': 'भुगतान सेटअप आवश्यक',
      'Gift card redemption': 'गिफ्ट कार्ड रिडीम करें',
      'Not available in this preview': 'इस पूर्वावलोकन में उपलब्ध नहीं',
      'Upcoming': 'आने वाली',
      'Previous': 'पिछली',
      'No bookings found': 'कोई बुकिंग नहीं मिली',
      'Help': 'सहायता',
      'Refund activity': 'रिफंड गतिविधि',
      'Payments and refunds are not connected in this preview.':
          'इस पूर्वावलोकन में भुगतान और रिफंड जुड़े नहीं हैं।',
      'Browse all help topics': 'सभी सहायता विषय देखें',
      'Booking': 'बुकिंग',
      'View your saved preview requests': 'सेव किए पूर्वावलोकन अनुरोध देखें',
      'Bookings in this preview are stored only in app memory. They are not sent to workers, and rescheduling or cancellation is not connected.': 'इस पूर्वावलोकन की बुकिंग केवल ऐप मेमोरी में रहती है। वे कर्मचारियों को नहीं भेजी जातीं; समय बदलना या रद्द करना जुड़ा नहीं है।',
      'Account': 'खाता',
      'Profile, login, and account settings': 'प्रोफ़ाइल, लॉगिन और खाता सेटिंग',
      'Profile and address details are temporary preview data. Account login and cloud sync are not connected.': 'प्रोफ़ाइल और पता अस्थायी पूर्वावलोकन डेटा हैं। खाता लॉगिन और क्लाउड सिंक जुड़े नहीं हैं।',
      'Billing, refunds, and transactions': 'बिल, रिफंड और लेन-देन',
      'No payment gateway is connected. This preview does not charge money, issue refunds, or provide real wallet credits.': 'भुगतान सेवा जुड़ी नहीं है। यह पूर्वावलोकन शुल्क, रिफंड या वास्तविक वॉलेट क्रेडिट नहीं देता।',
      'Service quality': 'सेवा की गुणवत्ता',
      'Preview limitations': 'पूर्वावलोकन की सीमाएँ',
      'No worker is dispatched in this preview, so visit reports and service-quality investigations are not available.': 'इस पूर्वावलोकन में कर्मचारी नहीं भेजे जाते, इसलिए विज़िट रिपोर्ट या सेवा-जाँच उपलब्ध नहीं है।',
      'Safety': 'सुरक्षा',
      'Security and safety-related concerns': 'सुरक्षा संबंधी जानकारी',
      'There is no LabourMitra emergency response team connected. In an emergency, contact local emergency services directly by calling 112.': 'LabourMitra की आपातकालीन टीम जुड़ी नहीं है। आपात स्थिति में 112 पर कॉल करें।',
      'This automated guide can explain the app preview. It is not connected to a support team.':
          'यह स्वचालित गाइड ऐप समझा सकता है; सहायता टीम से जुड़ा नहीं है।',
      'Open automated guide': 'स्वचालित गाइड खोलें',
      'Chat with Assistant': 'सहायक से चैट करें',
      'Mitra Interactive Assistant': 'Mitra स्वचालित सहायक',
      'Automated preview guide • no live support':
          'पूर्वावलोकन सहायक • लाइव सहायता नहीं',
      'Today': 'आज',
      'Mitra': 'Mitra',
      'Type your message here...': 'अपना संदेश यहाँ लिखें...',
      'Payments & Refunds': 'भुगतान और रिफंड',
      'Payment gateway is not connected': 'भुगतान सेवा जुड़ी नहीं है',
      'Saved preview bookings': 'सेव की गई बुकिंग',
      'View requests stored in this app session':
          'इस ऐप सत्र में सेव अनुरोध देखें',
      'Safety information': 'सुरक्षा जानकारी',
      'Emergency services: call 112': 'आपातकालीन सेवा: 112 पर कॉल करें',
      'My Account & Help Centre': 'मेरा खाता और सहायता केंद्र',
      'Personal details, addresses, FAQs': 'व्यक्तिगत जानकारी, पते और प्रश्न',
      'I’m an automated guide and can’t contact a support team. This preview has no live customer support.': 'मैं स्वचालित गाइड हूँ और सहायता टीम से संपर्क नहीं कर सकता। इस पूर्वावलोकन में लाइव सहायता नहीं है।',
      'This preview has no live safety team. For an emergency, contact local emergency services directly by calling 112.': 'इस पूर्वावलोकन में सुरक्षा टीम नहीं है। आपात स्थिति में 112 पर कॉल करें।',
      'Review & Book': 'जाँचें और बुक करें',
      'ID Verified': 'पहचान सत्यापित',
      'Edit profile': 'प्रोफ़ाइल संपादित करें',
      'Open profile': 'प्रोफ़ाइल खोलें',
      'Remove address': 'पता हटाएँ',
      'Location service (GPS) is turned off.': 'GPS स्थान सेवा बंद है।',
      'Location permission denied.': 'स्थान अनुमति नहीं मिली।',
      'Home services and local skilled help':
          'घरेलू सेवाएँ और स्थानीय कुशल सहायता',
      'Daily Helper': 'दैनिक सहायक',
      'Mason Mistri': 'राजमिस्त्री',
      'Electrician': 'इलेक्ट्रीशियन',
      'Plumber Fix': 'प्लंबर सेवा',
      'Carpenter': 'बढ़ई',
      'Wall Painter': 'पेंटर',
      'Tile & Marble': 'टाइल और मार्बल',
      'Shifting Help': 'सामान शिफ्टिंग',
      'Site Cleanup': 'साइट सफ़ाई',
      'General': 'सामान्य',
      'Civil & Finish': 'निर्माण और फिनिशिंग',
      'Technical': 'तकनीकी',
      'All': 'सभी',
      'Priority Dispatch': 'प्राथमिकता सेवा',
      'Extra Helper': 'अतिरिक्त सहायक',
      'Standard Shift': 'सामान्य शिफ्ट',
      'Extended Shift': 'लंबी शिफ्ट',
      'Full-Day Crew': 'पूरे दिन की टीम',
      'day': 'दिन',
      'days': 'दिन',
      'No refunds to show right now.': 'अभी दिखाने के लिए कोई रिफंड नहीं है।',
      'Trusted local home services, planned clearly':
          'स्थानीय घरेलू सेवाएँ, आसान योजना के साथ',
      'Everyday repairs': 'रोज़मर्रा की मरम्मत',
      'Skilled trades': 'कुशल कारीगर',
      'Moving and setup': 'शिफ्टिंग और सेटअप',
      'Browse all services': 'सभी सेवाएँ देखें',
      'Service search': 'सेवा खोजें',
      'Search services or describe a job': 'सेवा खोजें या काम बताएँ',
      'No matching services': 'कोई मिलती-जुलती सेवा नहीं',
      'Try another service name or category.': 'दूसरी सेवा या श्रेणी खोजें।',
      'Price guide': 'कीमत का अनुमान',
      'Indicative estimate': 'अनुमानित कीमत',
      'Final scope and price must be confirmed before work begins.':
          'काम शुरू होने से पहले काम और अंतिम कीमत की पुष्टि आवश्यक है।',
      'Rebook service': 'सेवा फिर बुक करें',
      'Book again': 'फिर से बुक करें',
      'Saved favourites could not be restored. Your services are still available.':
          'पसंदीदा सेवाएँ वापस नहीं मिल सकीं। बाकी सेवाएँ उपलब्ध हैं।',
      'Saved bookings could not be restored. Some requests may be missing.':
          'सेव की गई बुकिंग वापस नहीं मिलीं। कुछ अनुरोध दिखाई नहीं दे सकते।',
      'Favourite services': 'पसंदीदा सेवाएँ',
      'Save service': 'सेवा पसंदीदा में रखें',
      'Remove from favourites': 'पसंदीदा से हटाएँ',
      'Crew size': 'टीम का आकार',
      'Workers requested': 'अनुरोधित कर्मचारी',
      'Add work photos': 'काम की तस्वीरें जोड़ें',
      'Choose date': 'तारीख चुनें',
      'Reschedule request': 'अनुरोध का समय बदलें',
      'Cancel request': 'अनुरोध रद्द करें',
      'Repeat service': 'बार-बार सेवा',
      'One-time': 'एक बार',
      'Weekly': 'हर सप्ताह',
      'Monthly': 'हर महीने',
      'Your requested date is saved locally and is not a confirmed appointment.':
          'अनुरोधित तारीख डिवाइस पर सेव है; यह पक्की नियुक्ति नहीं है।',
      'Search': 'खोजें',
      'Clear': 'हटाएँ',
      'Continue': 'जारी रखें',
      'Done': 'पूरा हुआ',
      'Back': 'वापस',
      'Language': 'भाषा',
      'Choose app language': 'ऐप की भाषा चुनें',
      'English': 'English',
      'हिन्दी': 'हिन्दी',
      'मराठी': 'मराठी',
      'Language updated': 'भाषा अपडेट हुई',
      'Save changes': 'बदलाव सेव करें',
      'Select an arrival date': 'आने की तारीख चुनें',
      'Admin contact is not configured. No alert was sent.':
          'एडमिन का संपर्क सेट नहीं है। कोई अलर्ट नहीं भेजा गया।',
      'Booking updated on this device.': 'बुकिंग इस डिवाइस पर अपडेट हुई।',
      'Booking cancelled on this device.': 'बुकिंग इस डिवाइस पर रद्द हुई।',
      'Select a future date': 'भविष्य की तारीख चुनें',
      'Could not open the dialer. Please dial 112 manually.':
          'डायलर नहीं खुला। कृपया 112 पर कॉल करें।',
      'No admin contact is configured. This opens a text message so you can choose the official admin contact and send it yourself. For immediate danger, call 112.': 'एडमिन संपर्क सेट नहीं है। संदेश ऐप खुलेगा; अधिकृत एडमिन चुनकर स्वयं भेजें। तत्काल खतरे में 112 पर कॉल करें।',
      'SMS could not be opened. You can still call 112.':
          'SMS ऐप नहीं खुला। आप 112 पर कॉल कर सकते हैं।',
      'Fetching high-accuracy GPS pin...': 'सटीक GPS स्थान खोज रहे हैं...',
      'Live GPS location locked': 'वर्तमान GPS स्थान मिल गया',
      'Please enter a service address.': 'कृपया सेवा का पता दर्ज करें।',
      'Could not save local app data:': 'ऐप का स्थानीय डेटा सेव नहीं हो सका:',
      'Local booking could not be saved for future sessions.':
          'बुकिंग अगले ऐप सत्रों के लिए सेव नहीं हो सकी।',
      'LabourMitra helps you find local helpers, mistris, and technicians for home and site work in Indore. Browse a service, choose a slot, and review the estimate before confirming a booking.': 'LabourMitra आपको इंदौर में घर और साइट के काम के लिए स्थानीय सहायक, राजमिस्त्री और तकनीशियन खोजने में मदद करता है। सेवा चुनें, समय तय करें और बुकिंग से पहले अनुमान देखें।',
      'GENERAL SERVICE': 'सामान्य सेवा',
      'CIVIL & FINISH': 'निर्माण और फिनिशिंग',
      'TECHNICAL SERVICE': 'तकनीकी सेवा',
      'One visit. Everything handled.': 'एक विज़िट में काम पूरा।',
      'Local helpers for loading, unpacking, shifting & daily site support.':
          'सामान उठाने, खोलने, शिफ्टिंग और रोज़मर्रा के साइट काम के लिए सहायक।',
      'Solid brickwork & clean plaster.': 'मजबूत ईंट का काम और साफ प्लास्टर।',
      'Skilled mistri for wall repair, plaster, waterproofing & civil finishing.': 'दीवार मरम्मत, प्लास्टर, वॉटरप्रूफिंग और फिनिशिंग के लिए कुशल राजमिस्त्री।',
      'Safe wiring & switchboard fix.':
          'सुरक्षित वायरिंग और स्विचबोर्ड मरम्मत।',
      'MCBs, switches, fans, lights & quick electrical fault repairs.':
          'MCB, स्विच, पंखे, लाइट और बिजली की खराबी की मरम्मत।',
      'Zero leaks. Clean fittings.': 'लीकेज नहीं, साफ फिटिंग।',
      'Taps, mixers, concealed lines, washbasins & drainage fixes.':
          'नल, मिक्सर, पाइपलाइन, वॉशबेसिन और ड्रेनेज की मरम्मत।',
      'Sharp alignment & smooth hinges.': 'सही फिटिंग और सुचारु कब्ज़े।',
      'Doors, locks, drawers, channels & woodwork adjustments.':
          'दरवाज़े, ताले, ड्रॉअर और लकड़ी के काम की मरम्मत।',
      'Smooth coats & crisp edges.': 'चिकनी पेंटिंग और साफ किनारे।',
      'Putty patch-up, primer, interior & touch-up painting.':
          'पुट्टी मरम्मत, प्राइमर, इंटीरियर और टच-अप पेंटिंग।',
      'Level tiles & clean grouting.': 'समतल टाइल और साफ ग्राउटिंग।',
      'Flooring repair, skirting, bathroom & kitchen tile work.':
          'फर्श मरम्मत, स्कर्टिंग, बाथरूम और किचन टाइल का काम।',
      'Careful lifting & room shifting.': 'सावधानी से सामान उठाना और शिफ्टिंग।',
      'Boxes, appliances, furniture shifting & local room arrangement.':
          'बॉक्स, उपकरण और फर्नीचर शिफ्ट करना व कमरे में जमाना।',
      'Clean handover after work.': 'काम के बाद साफ-सुथरी जगह।',
      'Debris clearing, sweeping, mopping & dust-free finish.':
          'मलबा हटाना, झाड़ू-पोछा और धूल साफ करना।',
      'Could not restore saved bookings.':
          'सेव की गई बुकिंग वापस लोड नहीं हो सकी।',
      'Could not save language. Please try again.':
          'भाषा सेव नहीं हुई। कृपया फिर कोशिश करें।',
      'Booking saved for this session only. Local storage failed, and no provider was contacted.': 'बुकिंग केवल इस सत्र के लिए सेव हुई। स्थानीय संग्रहण विफल रहा; किसी प्रदाता से संपर्क नहीं हुआ।',
      'Your booking is saved on this device.':
          'आपकी बुकिंग इस डिवाइस पर सेव है।',
      'Choose a service, set a date and review your estimate.':
          'सेवा चुनें, तारीख तय करें और अनुमान देखें।',
      'Clear choices. No surprises.': 'स्पष्ट विकल्प। कोई छिपा हुआ शुल्क नहीं।',
      'Home and site services, planned around your day.':
          'आपके समय के अनुसार घर और साइट की सेवाएँ।',
      'Repairs  ·  Skilled trades  ·  Moving help':
          'मरम्मत  ·  कुशल कारीगर  ·  सामान शिफ्टिंग',
      'Preview wallet balance ': 'वॉलेट का पूर्वावलोकन शेष ',
      'Arrival date:': 'आने की तारीख:',
      'Shift & Add-ons': 'शिफ्ट और अतिरिक्त सेवाएँ',
      'Base': 'आधार राशि',
      'Book': 'बुक करें',
      'Provider not assigned': 'सेवा प्रदाता तय नहीं है',
      'Provider details are not available in this preview':
          'इस पूर्वावलोकन में सेवा प्रदाता का विवरण उपलब्ध नहीं है',
      'Site note:': 'कार्यस्थल निर्देश:',
      'jobs': 'काम',
      'avg': 'औसत',
      'Confirmed': 'पुष्टि हुई',
      'Requested': 'अनुरोध किया गया',
      'Cancelled': 'रद्द हुई',
      'Completed': 'पूरी हुई',
      'Search services': 'सेवाएँ खोजें',
      'Favourites': 'पसंदीदा',
      'No services match your search': 'आपकी खोज से मेल खाती सेवा नहीं मिली',
      'Choose another category to view services.':
          'सेवाएँ देखने के लिए दूसरी श्रेणी चुनें।',
      'Try a different service name or category.':
          'कोई दूसरा सेवा नाम या श्रेणी खोजें।',
      'Add favourite': 'पसंदीदा में जोड़ें',
      'Remove favourite': 'पसंदीदा से हटाएँ',
      'Favourite saved for this session only; device storage failed.':
          'पसंदीदा केवल इस सत्र के लिए सेव हुआ; डिवाइस पर सेव नहीं हो सका।',
    },
    'mr': {
      'Home': 'होम',
      'My Bookings': 'माझ्या बुकिंग',
      'Profile': 'प्रोफाइल',
      'Location': 'स्थान',
      'Service areas': 'सेवा क्षेत्र',
      'One Expert who can do it all': 'सर्व सेवांसाठी एकच ठिकाण',
      'MADE FOR LOCAL HOME SERVICES': 'स्थानिक घरगुती सेवांसाठी',
      'A clearer way to plan home services':
          'घरगुती सेवांचे नियोजन करण्याचा सोपा मार्ग',
      'Review the\nestimate': 'अंदाज तपासा',
      'Choose your\npreferred slot': 'सोयीची वेळ निवडा',
      'Adjust crew\nand add-ons': 'कामगार आणि अतिरिक्त सेवा निवडा',
      'LM  LabourMitra': 'LM  LabourMitra',
      'Elevating\neveryday living': 'दररोजचे जीवन अधिक सुंदर',
      'Browse home & site services and review your estimate':
          'घर व साइट सेवा पाहा आणि अंदाज तपासा',
      'Choose service location': 'सेवेचे ठिकाण निवडा',
      'Use Current Location (Auto Fetch)': 'सध्याचे ठिकाण वापरा',
      'Or enter address manually': 'किंवा पत्ता स्वतः लिहा',
      'House / plot / colony / city': 'घर / प्लॉट / कॉलनी / शहर',
      'Confirm Location': 'ठिकाण निश्चित करा',
      'Emergency SOS': 'आपत्कालीन मदत',
      'Emergency SOS & 112 Police': 'आपत्कालीन मदत आणि 112',
      'Dial 112. This preview cannot alert a LabourMitra safety team.': '112 वर कॉल करा. या पूर्वावलोकनातून LabourMitra सुरक्षा टीमला सूचना जात नाही.',
      'SOS': 'SOS',
      'Call 112': '112 वर कॉल करा',
      'Alert admin': 'अॅडमिनला सूचना द्या',
      'Admin alert is not configured.': 'अॅडमिन अलर्ट सेट केलेला नाही.',
      'Your message includes this booking reference and service address. Review it before sending.':
          'संदेशात बुकिंग क्रमांक आणि सेवा पत्ता असेल. पाठवण्यापूर्वी तपासा.',
      'Prepare admin message': 'अॅडमिन संदेश तयार करा',
      'Cancel': 'रद्द करा',
      'Close': 'बंद करा',
      'Call emergency services only if you need urgent help.':
          'तातडीची मदत आवश्यक असेल तेव्हाच आपत्कालीन सेवांना कॉल करा.',
      'Emergency help': 'आपत्कालीन मदत',
      'Payments are not connected in this preview. No support ticket was sent.': 'या पूर्वावलोकनात पेमेंट सेवा जोडलेली नाही. मदत विनंती पाठवलेली नाही.',
      'Live support is not available in this preview.':
          'या पूर्वावलोकनात थेट मदत उपलब्ध नाही.',
      'Request saved on this device (demo)':
          'बुकिंग विनंती या डिव्हाइसवर जतन केली',
      'Saved locally • demo': 'डिव्हाइसवर जतन • पूर्वावलोकन',
      'Please enter your name.': 'कृपया तुमचे नाव लिहा.',
      'Update Name': 'नाव बदला',
      'Enter your name': 'तुमचे नाव लिहा',
      'Save': 'जतन करा',
      'Preview app: requests stay on this device and are not sent to a service provider.': 'पूर्वावलोकन: विनंती या डिव्हाइसवर राहते; सेवा प्रदात्याकडे पाठवली जात नाही.',
      'Select shift mode': 'शिफ्ट निवडा',
      'Optional add-ons (per day)': 'ऐच्छिक अतिरिक्त सेवा (प्रति दिवस)',
      'Site instructions (optional)': 'कामाच्या ठिकाणच्या सूचना (ऐच्छिक)',
      'Add gate code, floor, parking info, or work notes...':
          'गेट कोड, मजला, पार्किंग किंवा कामाच्या सूचना लिहा...',
      'Live Estimate Breakdown': 'किंमतीचा तपशील',
      'Estimated Payable': 'अंदाजे एकूण रक्कम',
      'Arrival slot': 'येण्याची वेळ',
      'Select date': 'तारीख निवडा',
      'Choose English, Hindi, or Marathi': 'इंग्रजी, हिंदी किंवा मराठी निवडा',
      'Choose booking date': 'बुकिंगची तारीख निवडा',
      'Requested date only; availability must be confirmed by the service provider.': 'ही केवळ विनंतीची तारीख आहे; सेवा प्रदात्याकडून उपलब्धता निश्चित करावी लागेल.',
      'Booking Summary': 'बुकिंगचा सारांश',
      'Check your service request and estimate before saving it on this device.':
          'या डिव्हाइसवर जतन करण्यापूर्वी विनंती आणि अंदाज तपासा.',
      'Service:': 'सेवा:',
      'Provider: not assigned in this demo': 'सेवा प्रदाता अद्याप नेमलेला नाही',
      'Shift & Duration:': 'शिफ्ट आणि कालावधी:',
      'Arrival Slot:': 'येण्याची वेळ:',
      'Address:': 'पत्ता:',
      'Provider verification': 'सेवा प्रदाता पडताळणी',
      'Not available in preview': 'पूर्वावलोकनात उपलब्ध नाही',
      'Estimate • no payment taken': 'अंदाज • पैसे घेतलेले नाहीत',
      'Request saved on this device. No provider was contacted and no payment was taken.': 'विनंती या डिव्हाइसवर जतन झाली. प्रदात्याशी संपर्क किंवा पेमेंट झालेले नाही.',
      'Confirm Booking': 'बुकिंग निश्चित करा',
      'On-time arrival': 'वेळेवर आगमन',
      'Transparent pricing': 'पारदर्शक किंमत',
      'Flexible slot change': 'वेळ बदलण्याची सोय',
      'No service requests yet': 'अद्याप सेवा विनंत्या नाहीत',
      'Choose a service to create a request preview. In this demo, it stays on this device and is not sent to a provider.': 'विनंती तयार करण्यासाठी सेवा निवडा. हे पूर्वावलोकन या डिव्हाइसवरच राहते; प्रदात्याकडे पाठवले जात नाही.',
      'Explore services': 'सेवा पाहा',
      'Estimate only • no payment taken': 'फक्त अंदाज • पेमेंट घेतलेले नाही',
      'No add-ons': 'अतिरिक्त सेवा नाहीत',
      'Saved addresses': 'जतन केलेले पत्ते',
      'Select or manage a service location':
          'सेवेचा पत्ता निवडा किंवा व्यवस्थापित करा',
      'About LabourMitra': 'LabourMitra बद्दल',
      'How we bring trusted help closer': 'घरगुती सेवा अधिक जवळ आणत आहोत',
      'Legal & privacy': 'कायदेशीर माहिती आणि गोपनीयता',
      'Read how this preview handles your data':
          'या पूर्वावलोकनात तुमचा डेटा कसा वापरला जातो ते वाचा',
      'Sign out': 'साइन आउट',
      'Sign-in is not enabled in this preview':
          'या पूर्वावलोकनात साइन-इन उपलब्ध नाही',
      'Saved Addresses': 'जतन केलेले पत्ते',
      'Choose an address to use in your preview booking requests.':
          'पूर्वावलोकन बुकिंगसाठी पत्ता निवडा.',
      'No saved addresses yet. Add one below to make future bookings quicker.': 'अद्याप पत्ता जतन केलेला नाही. पुढील बुकिंग सोपे करण्यासाठी पत्ता जोडा.',
      'Current service address': 'सध्याचा सेवा पत्ता',
      'Service address updated.': 'सेवेचा पत्ता अपडेट झाला.',
      'Enter an address to save it.': 'पत्ता जतन करण्यासाठी तो लिहा.',
      'Address saved.': 'पत्ता जतन झाला.',
      'Add new address...': 'नवीन पत्ता जोडा...',
      'Add': 'जोडा',
      'Sign-in is unavailable': 'साइन-इन उपलब्ध नाही',
      'This preview has no account sign-in, so there is no session to end.': 'या पूर्वावलोकनात खाते साइन-इन नाही, त्यामुळे समाप्त करण्यासाठी सत्र नाही.',
      'Privacy & data use': 'गोपनीयता आणि डेटा वापर',
      'This is a demo preview, not a production service. This notice describes what this app build currently does.': 'हे अॅपचे पूर्वावलोकन आहे, प्रत्यक्ष सेवा नाही. या आवृत्तीत अॅप काय करते ते येथे दिले आहे.',
      'Information used in this preview': 'या पूर्वावलोकनात वापरलेली माहिती',
      'Profile details, service addresses, booking choices, and local preview booking summaries are stored on this device. If you sign in, your password is sent to the configured LabourMitra backend for authentication; this app does not save it. Your backend session cookie is stored on this device. Local preview bookings are not sent to workers.': 'प्रोफाइल तपशील, सेवा पत्ते, बुकिंग पर्याय आणि पूर्वावलोकन बुकिंगचा सारांश या डिव्हाइसवर जतन होतो. साइन इन केल्यावर पासवर्ड प्रमाणीकरणासाठी LabourMitra बॅकएंडला पाठवला जातो; अॅप तो जतन करत नाही. बॅकएंड सत्र कुकी या डिव्हाइसवर जतन होते. स्थानिक पूर्वावलोकन बुकिंग कामगारांकडे पाठवली जात नाही.',
      'Calls and emergency actions': 'कॉल आणि आपत्कालीन पर्याय',
      'The app requests device location only after you tap “Use Current Location”. Your device asks for permission. The resulting address is saved locally if you confirm it; this build does not send your coordinates to a LabourMitra server. You can deny or revoke location permission in your device settings.': '“वर्तमान स्थान वापरा” दाबल्यानंतरच अॅप स्थानाची परवानगी मागते. परवानगी तुमचे डिव्हाइस विचारेल. पुष्टी केल्यास मिळालेला पत्ता या डिव्हाइसवर जतन होतो; निर्देशांक LabourMitra सर्व्हरवर पाठवले जात नाहीत. डिव्हाइस सेटिंग्जमध्ये स्थान परवानगी नाकारता किंवा रद्द करता येते.',
      'If you tap “Call 112”, the app asks your device to open its phone/dialer app. It does not place the call automatically and does not send an SOS alert to a LabourMitra safety team.': '“112 वर कॉल करा” निवडल्यावर फोन अॅप उघडते. अॅप स्वतः कॉल करत नाही किंवा LabourMitra सुरक्षा टीमला SOS पाठवत नाही.',
      'Payments': 'पेमेंट',
      'No payment gateway is connected in this preview. Wallet amounts and on-screen estimates are not real money; no payment is charged and no real wallet funds are credited.': 'या पूर्वावलोकनात पेमेंट सेवा जोडलेली नाही. वॉलेट आणि अंदाज खरे पैसे नाहीत; पेमेंट घेतले किंवा जमा केले जात नाही.',
      'Sharing and analytics': 'माहिती शेअर करणे आणि विश्लेषण',
      'When you sign in, this app connects to the configured LabourMitra backend for account authentication and booking/status requests. This build has no advertising SDK or analytics service. Location permission and phone calls are handled through your device operating system when you choose those actions.': 'साइन इन केल्यावर खाते प्रमाणीकरण आणि बुकिंग/स्थिती विनंत्यांसाठी हे अॅप LabourMitra बॅकएंडशी जोडते. या आवृत्तीत जाहिरात SDK किंवा विश्लेषण सेवा नाही. स्थान परवानगी आणि फोन कॉल तुमच्या निवडीनुसार डिव्हाइसद्वारे हाताळले जातात.',
      'Storage and deletion': 'साठवण आणि हटवणे',
      'Profile and local preview data and the backend session cookie are stored on this device. Your password is not stored. Sign out removes the saved session cookie; clearing app storage also removes locally saved data. Account deletion and data export are not available in this app.': 'प्रोफाइल, स्थानिक पूर्वावलोकन डेटा आणि बॅकएंड सत्र कुकी या डिव्हाइसवर जतन होतात. पासवर्ड जतन होत नाही. साइन आउट केल्यावर सत्र कुकी हटते; अॅप स्टोरेज साफ केल्यावर स्थानिक डेटा देखील हटतो. या अॅपमध्ये खाते हटवणे आणि डेटा निर्यात उपलब्ध नाही.',
      'Before a public launch': 'सार्वजनिक लॉन्चपूर्वी',
      'This is a plain-language preview notice, not legal advice or a complete production privacy policy. Before public release, the app owner must confirm actual data flows and add the responsible business identity, contact details, service providers, retention periods, user rights, and applicable legal terms.': 'ही सोप्या भाषेतील पूर्वावलोकन सूचना आहे; कायदेशीर सल्ला किंवा पूर्ण गोपनीयता धोरण नाही. सार्वजनिक लॉन्चपूर्वी व्यवसायाची ओळख, संपर्क, डेटा प्रवाह, सेवा प्रदाते, साठवण कालावधी, वापरकर्ता हक्क आणि लागू अटी तपासून जोडाव्यात.',
      'Preview notice • for this app build':
          'पूर्वावलोकन सूचना • या अॅप आवृत्तीसाठी',
      'YOUR LABOURMITRA ACCOUNT': 'तुमचे LABOURMITRA खाते',
      'Home services, bookings and payments in one place':
          'घरगुती सेवा आणि बुकिंग एकाच ठिकाणी',
      'LabourMitra Pass: 3 Visits for ₹165 coming soon!':
          'LabourMitra पास: ₹165 मध्ये 3 भेटी लवकरच!',
      'MITRA PASS  ·  COMING SOON': 'MITRA PASS  ·  लवकरच',
      '3 visits for ₹165': '₹165 मध्ये 3 भेटी',
      'A little more value for repeat jobs': 'वारंवारच्या कामांसाठी अधिक बचत',
      'My bookings': 'माझ्या बुकिंग',
      'Mitra Money': 'Mitra वॉलेट',
      'Help & support': 'मदत आणि सहाय्य',
      'AT A GLANCE': 'थोडक्यात',
      'Your everyday essentials': 'तुमची महत्त्वाची माहिती',
      'ACCOUNT & PREFERENCES': 'खाते आणि पसंती',
      'Places, information and privacy': 'पत्ते, माहिती आणि गोपनीयता',
      'LABOURMITRA  ·  VERSION 1.0.0': 'LABOURMITRA  ·  आवृत्ती 1.0.0',
      'Profile details': 'प्रोफाइल तपशील',
      'Keep your contact details up to date':
          'तुमची संपर्क माहिती अद्ययावत ठेवा',
      'First Name': 'पहिले नाव',
      'Last Name': 'आडनाव',
      'Mobile': 'मोबाइल',
      'Email': 'ईमेल',
      'Email (optional)': 'ईमेल (ऐच्छिक)',
      'Enter your first name': 'तुमचे पहिले नाव लिहा',
      'Enter your last name': 'तुमचे आडनाव लिहा',
      'Enter a valid 10-digit Indian mobile number':
          'वैध 10 अंकी भारतीय मोबाइल क्रमांक लिहा',
      'Enter a valid email address': 'वैध ईमेल पत्ता लिहा',
      'Update profile': 'प्रोफाइल अपडेट करा',
      'Profile updated successfully!': 'प्रोफाइल यशस्वीपणे अपडेट झाले!',
      'Wallet top-up unavailable': 'वॉलेटमध्ये पैसे भरणे उपलब्ध नाही',
      'Payments are not connected in this preview. No money has been charged or added.': 'या पूर्वावलोकनात पेमेंट जोडलेले नाही. पैसे घेतले किंवा जमा केलेले नाहीत.',
      'Gift cards unavailable': 'गिफ्ट कार्ड उपलब्ध नाहीत',
      'Gift card redemption is not connected in this preview.':
          'या पूर्वावलोकनात गिफ्ट कार्ड रिडीम सुविधा जोडलेली नाही.',
      'LabourMitra': 'LabourMitra',
      'MONEY': 'वॉलेट',
      'Preview wallet balance': 'पूर्वावलोकन वॉलेट रक्कम',
      'This display is not real money. Payments and booking checkout are not connected in this preview.':
          'ही खरी रक्कम नाही. पेमेंट आणि बुकिंग चेकआउट जोडलेले नाही.',
      'Wallet top-ups unavailable': 'वॉलेटमध्ये पैसे भरणे उपलब्ध नाही',
      'A payment provider is not connected': 'पेमेंट सेवा जोडलेली नाही',
      'Payment preview': 'पेमेंट पूर्वावलोकन',
      'No funds will be added. Payment setup is required to enable top-ups.':
          'पैसे जमा होणार नाहीत. वॉलेट भरण्यासाठी पेमेंट सेवा आवश्यक आहे.',
      'Unavailable': 'उपलब्ध नाही',
      'Payment setup required': 'पेमेंट सेटअप आवश्यक',
      'Gift card redemption': 'गिफ्ट कार्ड रिडीम',
      'Not available in this preview': 'या पूर्वावलोकनात उपलब्ध नाही',
      'Upcoming': 'आगामी',
      'Previous': 'मागील',
      'No bookings found': 'बुकिंग सापडले नाही',
      'Help': 'मदत',
      'Refund activity': 'परताव्याची माहिती',
      'Payments and refunds are not connected in this preview.':
          'या पूर्वावलोकनात पेमेंट आणि परतावा जोडलेले नाहीत.',
      'Browse all help topics': 'मदतीचे सर्व विषय पाहा',
      'Booking': 'बुकिंग',
      'View your saved preview requests':
          'जतन केलेल्या पूर्वावलोकन विनंत्या पाहा',
      'Bookings in this preview are stored only in app memory. They are not sent to workers, and rescheduling or cancellation is not connected.': 'या पूर्वावलोकनातील बुकिंग अॅप मेमरीतच राहतात. कामगारांना पाठवली जात नाहीत; वेळ बदलणे किंवा रद्द करणे जोडलेले नाही.',
      'Account': 'खाते',
      'Profile, login, and account settings': 'प्रोफाइल, लॉगिन आणि खाते सेटिंग',
      'Profile and address details are temporary preview data. Account login and cloud sync are not connected.': 'प्रोफाइल आणि पत्ता तात्पुरता पूर्वावलोकन डेटा आहे. खाते लॉगिन आणि क्लाउड सिंक जोडलेले नाही.',
      'Billing, refunds, and transactions': 'बिलिंग, परतावा आणि व्यवहार',
      'No payment gateway is connected. This preview does not charge money, issue refunds, or provide real wallet credits.': 'पेमेंट सेवा जोडलेली नाही. या पूर्वावलोकनात पैसे घेतले किंवा परत केले जात नाहीत; वॉलेट क्रेडिट खरे नाही.',
      'Service quality': 'सेवेची गुणवत्ता',
      'Preview limitations': 'पूर्वावलोकनाच्या मर्यादा',
      'No worker is dispatched in this preview, so visit reports and service-quality investigations are not available.': 'या पूर्वावलोकनात कामगार पाठवले जात नाहीत; भेट अहवाल किंवा सेवा तपासणी उपलब्ध नाही.',
      'Safety': 'सुरक्षा',
      'Security and safety-related concerns': 'सुरक्षा विषयक माहिती',
      'There is no LabourMitra emergency response team connected. In an emergency, contact local emergency services directly by calling 112.': 'LabourMitra आपत्कालीन मदत टीम जोडलेली नाही. आपत्कालीन परिस्थितीत 112 वर कॉल करा.',
      'This automated guide can explain the app preview. It is not connected to a support team.':
          'हा स्वयंचलित मार्गदर्शक अॅप समजावतो; मदत टीमशी जोडलेला नाही.',
      'Open automated guide': 'स्वयंचलित मार्गदर्शक उघडा',
      'Chat with Assistant': 'सहाय्यकाशी संवाद',
      'Mitra Interactive Assistant': 'Mitra स्वयंचलित सहाय्यक',
      'Automated preview guide • no live support':
          'पूर्वावलोकन सहाय्यक • थेट मदत नाही',
      'Today': 'आज',
      'Mitra': 'Mitra',
      'Type your message here...': 'तुमचा संदेश येथे लिहा...',
      'Payments & Refunds': 'पेमेंट आणि परतावा',
      'Payment gateway is not connected': 'पेमेंट सेवा जोडलेली नाही',
      'Saved preview bookings': 'जतन केलेली पूर्वावलोकन बुकिंग',
      'View requests stored in this app session':
          'या अॅप सत्रात जतन केलेल्या विनंत्या पाहा',
      'Safety information': 'सुरक्षा माहिती',
      'Emergency services: call 112': 'आपत्कालीन सेवा: 112 वर कॉल करा',
      'My Account & Help Centre': 'माझे खाते आणि मदत केंद्र',
      'Personal details, addresses, FAQs': 'वैयक्तिक माहिती, पत्ते आणि प्रश्न',
      'I’m an automated guide and can’t contact a support team. This preview has no live customer support.': 'मी स्वयंचलित मार्गदर्शक आहे; मदत टीमशी संपर्क करू शकत नाही. या पूर्वावलोकनात थेट ग्राहक मदत नाही.',
      'This preview has no live safety team. For an emergency, contact local emergency services directly by calling 112.': 'या पूर्वावलोकनात सुरक्षा टीम नाही. आपत्कालीन स्थितीत 112 वर कॉल करा.',
      'Review & Book': 'तपासा आणि बुक करा',
      'ID Verified': 'ओळख पडताळलेली',
      'Edit profile': 'प्रोफाइल संपादित करा',
      'Open profile': 'प्रोफाइल उघडा',
      'Remove address': 'पत्ता हटवा',
      'Location service (GPS) is turned off.': 'GPS स्थान सेवा बंद आहे.',
      'Location permission denied.': 'स्थान परवानगी नाकारली.',
      'Daily Helper': 'दैनिक मदतनीस',
      'Mason Mistri': 'गवंडी',
      'Electrician': 'इलेक्ट्रिशियन',
      'Plumber Fix': 'प्लंबर सेवा',
      'Carpenter': 'सुतार',
      'Wall Painter': 'रंगकाम करणारा',
      'Tile & Marble': 'टाइल आणि मार्बल',
      'Shifting Help': 'सामान हलवण्यास मदत',
      'Site Cleanup': 'साइट स्वच्छता',
      'General': 'सामान्य',
      'Civil & Finish': 'बांधकाम आणि फिनिशिंग',
      'Technical': 'तांत्रिक',
      'All': 'सर्व',
      'Priority Dispatch': 'प्राधान्य सेवा',
      'Extra Helper': 'अतिरिक्त मदतनीस',
      'Standard Shift': 'नियमित शिफ्ट',
      'Extended Shift': 'वाढीव शिफ्ट',
      'Full-Day Crew': 'पूर्ण दिवसाची टीम',
      'day': 'दिवस',
      'days': 'दिवस',
      'Trusted local home services, planned clearly':
          'स्थानिक घरगुती सेवा, सोप्या नियोजनासह',
      'Everyday repairs': 'दैनंदिन दुरुस्ती',
      'Skilled trades': 'कुशल कारागीर',
      'Moving and setup': 'हलवणे आणि मांडणी',
      'Browse all services': 'सर्व सेवा पाहा',
      'Service search': 'सेवा शोधा',
      'Search services or describe a job': 'सेवा शोधा किंवा काम सांगा',
      'No matching services': 'जुळणारी सेवा नाही',
      'Try another service name or category.':
          'दुसरे सेवा नाव किंवा प्रकार शोधा.',
      'Price guide': 'किंमत मार्गदर्शक',
      'Indicative estimate': 'अंदाजे किंमत',
      'Final scope and price must be confirmed before work begins.':
          'काम सुरू होण्यापूर्वी कामाचा तपशील आणि अंतिम किंमत निश्चित करा.',
      'Rebook service': 'सेवा पुन्हा बुक करा',
      'Book again': 'पुन्हा बुक करा',
      'Saved favourites could not be restored. Your services are still available.':
          'आवडत्या सेवा परत मिळाल्या नाहीत. इतर सेवा उपलब्ध आहेत.',
      'Saved bookings could not be restored. Some requests may be missing.':
          'जतन केलेल्या बुकिंग परत मिळाल्या नाहीत. काही विनंत्या दिसणार नाहीत.',
      'Favourite services': 'आवडत्या सेवा',
      'Save service': 'सेवा आवडतीत जोडा',
      'Remove from favourites': 'आवडत्यांमधून काढा',
      'Crew size': 'कामगारांची संख्या',
      'Workers requested': 'विनंती केलेले कामगार',
      'Add work photos': 'कामाचे फोटो जोडा',
      'Choose date': 'तारीख निवडा',
      'Reschedule request': 'विनंतीची वेळ बदला',
      'Cancel request': 'विनंती रद्द करा',
      'Repeat service': 'पुन्हा सेवा',
      'One-time': 'एकदाच',
      'Weekly': 'दर आठवड्याला',
      'Monthly': 'दर महिन्याला',
      'Your requested date is saved locally and is not a confirmed appointment.':
          'विनंतीची तारीख डिव्हाइसवर जतन आहे; भेट निश्चित झालेली नाही.',
      'Search': 'शोधा',
      'Clear': 'पुसून टाका',
      'Continue': 'पुढे जा',
      'Done': 'पूर्ण',
      'Back': 'मागे',
      'Language': 'भाषा',
      'Choose app language': 'अॅपची भाषा निवडा',
      'Language updated': 'भाषा अपडेट झाली',
      'Save changes': 'बदल जतन करा',
      'Select an arrival date': 'येण्याची तारीख निवडा',
      'Admin contact is not configured. No alert was sent.':
          'अॅडमिन संपर्क सेट केलेला नाही. कोणताही अलर्ट पाठवला नाही.',
      'SMS could not be opened. You can still call 112.':
          'SMS अॅप उघडता आले नाही. तरीही 112 वर कॉल करू शकता.',
      'Booking updated on this device.': 'बुकिंग या डिव्हाइसवर अपडेट झाले.',
      'Booking cancelled on this device.': 'बुकिंग या डिव्हाइसवर रद्द झाले.',
      'Select a future date': 'भविष्यातील तारीख निवडा',
      'Could not open the dialer. Please dial 112 manually.':
          'डायलर उघडले नाही. कृपया 112 वर कॉल करा.',
      'No admin contact is configured. This opens a text message so you can choose the official admin contact and send it yourself. For immediate danger, call 112.': 'अॅडमिन संपर्क सेट केलेला नाही. संदेश अॅप उघडेल; अधिकृत अॅडमिन निवडून स्वतः पाठवा. तातडीच्या धोक्यात 112 वर कॉल करा.',
      'Fetching high-accuracy GPS pin...': 'अचूक GPS ठिकाण शोधत आहोत...',
      'Live GPS location locked': 'सध्याचे GPS ठिकाण मिळाले',
      'Please enter a service address.': 'कृपया सेवेचा पत्ता लिहा.',
      'Could not save local app data:': 'अॅपचा स्थानिक डेटा जतन करता आला नाही:',
      'Local booking could not be saved for future sessions.':
          'बुकिंग पुढील अॅप सत्रांसाठी जतन करता आले नाही.',
      'LabourMitra helps you find local helpers, mistris, and technicians for home and site work in Indore. Browse a service, choose a slot, and review the estimate before confirming a booking.': 'LabourMitra इंदूरमधील घर आणि साइटच्या कामांसाठी स्थानिक मदतनीस, गवंडी आणि तंत्रज्ञ शोधण्यास मदत करते. सेवा निवडा, वेळ ठरवा आणि बुकिंगपूर्वी अंदाज तपासा.',
      'GENERAL SERVICE': 'सामान्य सेवा',
      'CIVIL & FINISH': 'बांधकाम आणि फिनिशिंग',
      'TECHNICAL SERVICE': 'तांत्रिक सेवा',
      'One visit. Everything handled.': 'एका भेटीत काम पूर्ण.',
      'Local helpers for loading, unpacking, shifting & daily site support.':
          'सामान उचलणे, उघडणे, हलवणे आणि साइटवरील रोजच्या कामासाठी मदतनीस.',
      'Solid brickwork & clean plaster.': 'मजबूत बांधकाम आणि स्वच्छ प्लास्टर.',
      'Skilled mistri for wall repair, plaster, waterproofing & civil finishing.':
          'भिंत दुरुस्ती, प्लास्टर, वॉटरप्रूफिंग आणि फिनिशिंगसाठी कुशल गवंडी.',
      'Safe wiring & switchboard fix.':
          'सुरक्षित वायरिंग आणि स्विचबोर्ड दुरुस्ती.',
      'MCBs, switches, fans, lights & quick electrical fault repairs.':
          'MCB, स्विच, पंखे, दिवे आणि विद्युत बिघाडाची दुरुस्ती.',
      'Zero leaks. Clean fittings.': 'गळती नाही, स्वच्छ फिटिंग.',
      'Taps, mixers, concealed lines, washbasins & drainage fixes.':
          'नळ, मिक्सर, पाइपलाइन, वॉशबेसिन आणि ड्रेनेज दुरुस्ती.',
      'Sharp alignment & smooth hinges.': 'अचूक बसवणी आणि सुरळीत बिजागरी.',
      'Doors, locks, drawers, channels & woodwork adjustments.':
          'दरवाजे, कुलूप, ड्रॉवर आणि लाकडी कामाची दुरुस्ती.',
      'Smooth coats & crisp edges.': 'गुळगुळीत रंगकाम आणि स्वच्छ कडा.',
      'Putty patch-up, primer, interior & touch-up painting.':
          'पुट्टी दुरुस्ती, प्रायमर, आतील रंगकाम आणि टच-अप.',
      'Level tiles & clean grouting.': 'समतल टाइल्स आणि स्वच्छ ग्राउटिंग.',
      'Flooring repair, skirting, bathroom & kitchen tile work.':
          'फरशी दुरुस्ती, स्कर्टिंग, बाथरूम आणि किचन टाइल्सचे काम.',
      'Careful lifting & room shifting.': 'काळजीपूर्वक सामान उचलणे आणि हलवणे.',
      'Boxes, appliances, furniture shifting & local room arrangement.':
          'बॉक्स, उपकरणे आणि फर्निचर हलवणे व खोलीत मांडणी.',
      'Clean handover after work.': 'कामानंतर स्वच्छ जागा.',
      'Debris clearing, sweeping, mopping & dust-free finish.':
          'मलबा काढणे, झाडणे, पुसणे आणि धूळमुक्त स्वच्छता.',
      'Home services and local skilled help':
          'घरगुती सेवा आणि स्थानिक कुशल मदत',
      'Could not restore saved bookings.':
          'जतन केलेली बुकिंग परत मिळवता आली नाही.',
      'Could not save language. Please try again.':
          'भाषा जतन झाली नाही. कृपया पुन्हा प्रयत्न करा.',
      'Booking saved for this session only. Local storage failed, and no provider was contacted.': 'बुकिंग फक्त या सत्रासाठी जतन झाली. स्थानिक साठवण अयशस्वी झाली; प्रदात्याशी संपर्क झाला नाही.',
      'No admin contact is configured. This opens a text message so you can choose the official admin contact and send it yourself.': 'अॅडमिन संपर्क सेट केलेला नाही. संदेश अॅप उघडेल; अधिकृत अॅडमिन निवडून स्वतः पाठवा.',
      'Your booking is saved on this device.':
          'तुमची बुकिंग या डिव्हाइसवर जतन झाली.',
      'Choose a service, set a date and review your estimate.':
          'सेवा निवडा, तारीख ठरवा आणि अंदाज तपासा.',
      'Clear choices. No surprises.':
          'स्पष्ट पर्याय. कोणतेही आश्चर्यकारक शुल्क नाही.',
      'Home and site services, planned around your day.':
          'तुमच्या वेळेनुसार घर आणि साइटवरील सेवा.',
      'Repairs  ·  Skilled trades  ·  Moving help':
          'दुरुस्ती  ·  कुशल कारागीर  ·  सामान हलवणे',
      'Preview wallet balance ': 'वॉलेटची पूर्वावलोकन शिल्लक ',
      'Arrival date:': 'आगमनाची तारीख:',
      'Shift & Add-ons': 'शिफ्ट आणि अतिरिक्त सेवा',
      'Base': 'मूळ रक्कम',
      'Book': 'बुक करा',
      'Provider not assigned': 'सेवा प्रदाता नेमलेला नाही',
      'Provider details are not available in this preview':
          'या पूर्वावलोकनात सेवा प्रदात्याची माहिती उपलब्ध नाही',
      'Site note:': 'कामाच्या ठिकाणची सूचना:',
      'jobs': 'कामे',
      'avg': 'सरासरी',
      'Confirmed': 'पुष्टी झाली',
      'Requested': 'विनंती केली',
      'Cancelled': 'रद्द झाली',
      'Completed': 'पूर्ण झाली',
      'Search services': 'सेवा शोधा',
      'Favourites': 'आवडते',
      'No services match your search':
          'तुमच्या शोधाशी जुळणारी सेवा सापडली नाही',
      'Choose another category to view services.':
          'सेवा पाहण्यासाठी दुसरी श्रेणी निवडा.',
      'Try a different service name or category.':
          'दुसरे सेवा नाव किंवा श्रेणी शोधा.',
      'Add favourite': 'आवडत्यांमध्ये जोडा',
      'Remove favourite': 'आवडत्यांमधून काढा',
      'Favourite saved for this session only; device storage failed.': 'आवडती सेवा फक्त या सत्रासाठी जतन झाली; डिव्हाइसवर जतन होऊ शकली नाही.',
    },
  };

  static String translate(String source, Locale locale) {
    final language = _translations[locale.languageCode];
    if (language == null || locale.languageCode == 'en') return source;

    final exact = language[source];
    if (exact != null) return exact;

    return _translateDynamic(source, language);
  }

  static String _translateDynamic(String source, Map<String, String> language) {
    String tr(String value) => language[value] ?? value;

    final bookingCount = RegExp(r'^My bookings\n\((\d+)\)$').firstMatch(source);
    if (bookingCount != null) {
      return '${tr('My bookings')}\n(${bookingCount.group(1)})';
    }

    final pricePerDay = RegExp(r'^₹(\d+)/day$').firstMatch(source);
    if (pricePerDay != null) {
      return '₹${pricePerDay.group(1)}/${tr('day')}';
    }

    final serviceRow = RegExp(r'^Service: (.+)$').firstMatch(source);
    if (serviceRow != null) {
      return '${tr('Service:')} ${tr(serviceRow.group(1)!)}';
    }

    final arrivalRow = RegExp(r'^Arrival Slot: (.+)$').firstMatch(source);
    if (arrivalRow != null) {
      return '${tr('Arrival Slot:')} ${arrivalRow.group(1)}';
    }

    final addressRow = RegExp(r'^Address: (.+)$').firstMatch(source);
    if (addressRow != null) {
      return '${tr('Address:')} ${addressRow.group(1)}';
    }

    final arrivalDate = RegExp(r'^Arrival date: (.+)$').firstMatch(source);
    if (arrivalDate != null) {
      return '${tr('Arrival date:')} ${arrivalDate.group(1)}';
    }

    final shiftDuration = RegExp(r'^Shift & Duration: (.+) • (\d+) (Day|Days)$')
        .firstMatch(source);
    if (shiftDuration != null) {
      final count = int.parse(shiftDuration.group(2)!);
      return '${tr('Shift & Duration:')} '
          '${tr(shiftDuration.group(1)!)} • $count '
          '${tr(count == 1 ? 'day' : 'days')}';
    }

    final bookEstimate = RegExp(r'^Book (\d+) (Day|Days) • ₹(\d+)$')
        .firstMatch(source);
    if (bookEstimate != null) {
      final count = int.parse(bookEstimate.group(1)!);
      return '${tr('Book')} $count ${tr(count == 1 ? 'day' : 'days')} '
          '• ₹${bookEstimate.group(3)}';
    }

    final addonPrice = RegExp(r'^(.+) \(\+₹(\d+)/day\)$').firstMatch(source);
    if (addonPrice != null) {
      return '${tr(addonPrice.group(1)!)} (+₹${addonPrice.group(2)}/${tr('day')})';
    }

    final baseAmount = RegExp(r'^Base \((\d+) (day|days)\)$')
        .firstMatch(source);
    if (baseAmount != null) {
      return '${tr('Base')} (${baseAmount.group(1)} '
          '${tr(baseAmount.group(2)!)})';
    }

    final shiftAndAddons = RegExp(r'^Shift & Add-ons \(₹(\d+)/day avg\)$')
        .firstMatch(source);
    if (shiftAndAddons != null) {
      return '${tr('Shift & Add-ons')} '
          '(₹${shiftAndAddons.group(1)}/${tr('day')} ${tr('avg')})';
    }

    final addon = RegExp(r'^\+ (.+)$').firstMatch(source);
    if (addon != null) {
      return '+ ${tr(addon.group(1)!)}';
    }

    final providerDetails = RegExp(
      r'^(.+) • Provider details are not available in this preview$',
    ).firstMatch(source);
    if (providerDetails != null) {
      return '${tr(providerDetails.group(1)!)} • '
          '${tr('Provider details are not available in this preview')}';
    }

    final providerUnassigned = RegExp(r'^Provider not assigned • (.+)$')
        .firstMatch(source);
    if (providerUnassigned != null) {
      return '${tr('Provider not assigned')} • ${providerUnassigned.group(1)}';
    }

    final bookingOptions = RegExp(r'^(.+) • (.+)$').firstMatch(source);
    if (bookingOptions != null &&
        [
          'Standard Shift',
          'Extended Shift',
          'Full-Day Crew',
        ].contains(bookingOptions.group(1))) {
      final options = bookingOptions.group(2)!.split(', ').map(tr).join(', ');
      return '${tr(bookingOptions.group(1)!)} • $options';
    }

    final bookingSummary = RegExp(r'^(.+) • (\d+) (Day|Days)$')
        .firstMatch(source);
    if (bookingSummary != null) {
      final count = int.parse(bookingSummary.group(2)!);
      return '${tr(bookingSummary.group(1)!)} • $count '
          '${tr(count == 1 ? 'day' : 'days')}';
    }

    final bookingReference = RegExp(r'^(.+) • (.+)$').firstMatch(source);
    if (bookingReference != null &&
        bookingReference.group(1)!.startsWith('Booking ')) {
      return '${bookingReference.group(1)} • '
          '${tr(bookingReference.group(2)!)}';
    }

    final localBookingStatus = RegExp(r'^(.+) • Saved locally • demo$')
        .firstMatch(source);
    if (localBookingStatus != null) {
      return '${localBookingStatus.group(1)} • ${tr('Saved locally • demo')}';
    }

    final statusRow = RegExp(r'^(.+) • (.+)$').firstMatch(source);
    if (statusRow != null && language.containsKey(statusRow.group(2))) {
      return '${statusRow.group(1)} • ${tr(statusRow.group(2)!)}';
    }

    final siteNote = RegExp(r'^Site note: (.+)$').firstMatch(source);
    if (siteNote != null) {
      return '${tr('Site note:')} ${siteNote.group(1)}';
    }

    final jobCount = RegExp(r'^(\d+)\+ jobs$').firstMatch(source);
    if (jobCount != null) {
      return '${jobCount.group(1)}+ ${tr('jobs')}';
    }

    final dayCount = RegExp(r'^(\d+) (day|days|Day|Days)$').firstMatch(source);
    if (dayCount != null) {
      return '${dayCount.group(1)} ${tr(dayCount.group(2)!.toLowerCase())}';
    }

    return source;
  }
}
