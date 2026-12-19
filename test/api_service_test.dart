import 'package:flutter_test/flutter_test.dart';
import 'package:labourmitra_customer/api_service.dart';

void main() {
  test('remote booking model requires and preserves a database integer id', () {
    final booking = RemoteBooking.fromJson({
      'id': 42,
      'category': 'Electrician',
      'booking_status': 'Searching for Labour',
    });

    expect(booking.id, 42);
    expect(booking.status, 'Searching for Labour');
    expect(
      () => RemoteBooking.fromJson({'id': 'LM-902'}),
      throwsFormatException,
    );
  });
}
