// Sign-in and registration errors say what actually went wrong (2026-12-10):
// every 401 read "Invalid username or MPIN." — even a wrong parent MPIN while
// registering, or a wrong authenticator code — and 422s kept Pydantic's
// "Value error, " prefix.
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mindforge/features/auth/providers/auth_provider.dart';

DioException _http(int status, Object? body) {
  final req = RequestOptions(path: '/auth/register');
  return DioException(
    requestOptions: req,
    type: DioExceptionType.badResponse,
    response: Response(requestOptions: req, statusCode: status, data: body),
  );
}

void main() {
  test('a wrong parent MPIN says so', () {
    expect(authErrorMessage(_http(401, {'detail': 'Parent username or MPIN is incorrect.'})),
        'Parent username or MPIN is incorrect.');
  });

  test('a wrong authenticator code says so', () {
    expect(authErrorMessage(_http(401, {'detail': 'Invalid authentication code.'})),
        'Invalid authentication code.');
  });

  test('a 401 with no sentence keeps the old wording', () {
    expect(authErrorMessage(_http(401, null)), 'Invalid username or MPIN.');
    expect(authErrorMessage(_http(401, {'detail': 'mfa_required'})),
        'Invalid username or MPIN.');
  });

  test("a field error drops Pydantic's prefix", () {
    expect(
        authErrorMessage(_http(422, {
          'detail': [
            {'type': 'value_error', 'loc': ['body', 'phone'],
             'msg': 'Value error, Enter a phone number with 7 to 15 digits.'}
          ]
        })),
        'Enter a phone number with 7 to 15 digits.');
  });

  test('a plain detail is shown as is', () {
    expect(authErrorMessage(_http(409, {'detail': 'Username already taken.'})),
        'Username already taken.');
  });
}
