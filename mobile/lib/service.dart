import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';

typedef Json = Map<String, dynamic>;

List<Json> records(dynamic value) =>
    value is List ? value.whereType<Json>().toList() : [];

/// Only the emulator and USB reverse tunnel get an HTTP exception.
Uri serverOrigin(String value) {
  final uri = Uri.parse(value.trim());
  const local = {'127.0.0.1', 'localhost', '10.0.2.2'};
  if (uri.host.isEmpty ||
      uri.userInfo.isNotEmpty ||
      uri.hasQuery ||
      uri.hasFragment ||
      (uri.path.isNotEmpty && uri.path != '/') ||
      !(uri.scheme == 'https' ||
          (uri.scheme == 'http' && local.contains(uri.host)))) {
    throw const FormatException('Expected an HTTPS origin');
  }
  return Uri.parse(uri.origin);
}

class Phone {
  static const channel = MethodChannel('in.tech4bharat.maarumitra/phone');
  Future<String?> read(String key) => channel.invokeMethod<String>('read', key);
  Future<void> save(String key, String value) =>
      channel.invokeMethod<void>('save', {'key': key, 'value': value});
  Future<void> open(Uri uri) async {
    if (!{'https', 'http'}.contains(uri.scheme) ||
        uri.host.isEmpty ||
        uri.userInfo.isNotEmpty) {
      throw const FormatException('Invalid link');
    }
    await channel.invokeMethod<void>('open', uri.toString());
  }

  Future<void> speak(String lang, String text) =>
      channel.invokeMethod<void>('speak', {'lang': lang, 'text': text});
  Future<void> stop() => channel.invokeMethod<void>('stop');
}

class Api {
  Api(this.origin);
  final Uri origin;
  Future<Json> get(String path, [Map<String, String> query = const {}]) =>
      _request('GET', path, query, null);
  Future<Json> post(String path, Json body) => _request('POST', path, {}, body);
  Future<Json> _request(
    String method,
    String path,
    Map<String, String> query,
    Json? body,
  ) async {
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 10)
      ..userAgent = 'maaru-mitra-android/0.1';
    try {
      final uri = origin.replace(
        path: '/api/$path',
        queryParameters: query.isEmpty ? null : query,
      );
      final request = await client.openUrl(method, uri);
      request.followRedirects = false;
      request.headers.set('Accept', 'application/json');
      if (body != null) {
        request.headers.contentType = ContentType.json;
        final bytes = utf8.encode(jsonEncode(body));
        request.contentLength = bytes.length;
        request.add(bytes);
      }
      final response = await request.close().timeout(
        const Duration(seconds: 60),
        onTimeout: () => throw TimeoutException('Request timed out: $path'),
      );
      if (response.statusCode == 429 || response.statusCode >= 500) {
        throw HttpException('HTTP ${response.statusCode}');
      }
      if (response.statusCode != 200) {
        throw StateError('HTTP ${response.statusCode}');
      }
      return jsonDecode(
        await utf8.decoder
            .bind(response)
            .join()
            .timeout(const Duration(seconds: 30)),
      ) as Json;
    } finally {
      client.close(force: true);
    }
  }
}

class Feed {
  const Feed(this.body, {this.saved = false});
  final Json body;
  final bool saved;
}

Future<Feed> loadFeed(
  Api api,
  Phone phone,
  String path,
  Map<String, String> query, {
  bool cache = false,
}) async {
  final key = '${api.origin.origin}|${Uri(path: path, queryParameters: query)}';
  late final Json fresh;
  try {
    fresh = await api.get(path, query);
  } catch (error) {
    if (!cache || (error is! IOException && error is! TimeoutException)) {
      rethrow;
    }
    final raw = await phone.read(key);
    if (raw == null) rethrow;
    return Feed(jsonDecode(raw) as Json, saved: true);
  }
  if (cache) {
    try {
      await phone.save(key, jsonEncode(fresh));
    } on PlatformException {
      /* The online response still works. */
    }
  }
  return Feed(fresh);
}

String indiaDay(DateTime now) => now
    .toUtc()
    .add(const Duration(hours: 5, minutes: 30))
    .toIso8601String()
    .substring(0, 10);

List<Json> visibleBriefItems(Json body, String today) =>
    records(body['items']).where((item) {
      for (final field in ['date', 'checked_on', 'issued_on']) {
        final date = item[field];
        if (date is String && date.compareTo(today) > 0) {
          return false;
        }
      }
      if (item['kind'] == 'weather' &&
          item['status'] == 'current' &&
          body['as_of'] != today) {
        return false;
      }
      if (item['kind'] != 'advisory') return true;
      final until = item['valid_until'];
      return (until == null && item['status'] == 'reference') ||
          (until is String && until.compareTo(today) >= 0);
    }).toList();
