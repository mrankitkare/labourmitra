import 'package:flutter/material.dart';

import 'app_localization.dart';

const Color _kTrustNavy = Color(0xFF0B132B);
const Color _kTrustGold = Color(0xFFC69214);
const Color _kTrustIvory = Color(0xFFFDF8EC);
const Color _kTrustBorder = Color(0xFFE6E0D4);

class TrustBookingCard extends StatelessWidget {
  final String serviceTitle;
  final String estimatedPrice;
  final String estimatedTime;
  final String extraNote;
  final int? completedJobs;
  final bool isVerified;
  final String? highlightBadge;
  final String? siteNote;
  final List<String> activeAddons;
  final VoidCallback? onBookPressed;

  const TrustBookingCard({
    super.key,
    required this.serviceTitle,
    required this.estimatedPrice,
    required this.estimatedTime,
    this.extraNote = 'Spare parts or new materials are charged separately after prior approval.',
    this.completedJobs,
    this.isVerified = false,
    this.highlightBadge,
    this.siteNote,
    this.activeAddons = const [],
    this.onBookPressed,
  });

  @override
  Widget build(BuildContext context) {
    final formattedPrice = estimatedPrice.startsWith('₹')
        ? 'Est. $estimatedPrice'
        : 'Est. ₹$estimatedPrice';

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: _kTrustBorder),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0F000000),
            blurRadius: 16,
            offset: Offset(0, 6),
          ),
        ],
      ),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Expanded(
                  child: AppText(
                    serviceTitle,
                    style: const TextStyle(
                      fontSize: 16.5,
                      fontWeight: FontWeight.w800,
                      color: _kTrustNavy,
                    ),
                  ),
                ),
                const SizedBox(width: 8),
                if (isVerified)
                  Container(
                    padding: const EdgeInsets.symmetric(
                      horizontal: 10,
                      vertical: 5,
                    ),
                    decoration: BoxDecoration(
                      color: _kTrustIvory,
                      border: Border.all(color: _kTrustGold),
                      borderRadius: BorderRadius.circular(20),
                    ),
                    child: const Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Icon(Icons.verified, size: 15, color: _kTrustNavy),
                        SizedBox(width: 4),
                        AppText(
                          'ID Verified',
                          style: TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: _kTrustNavy,
                          ),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
            if (highlightBadge != null &&
                highlightBadge!.trim().isNotEmpty) ...[
              const SizedBox(height: 8),
              Container(
                padding: const EdgeInsets.symmetric(
                  horizontal: 10,
                  vertical: 5,
                ),
                decoration: BoxDecoration(
                  color: _kTrustNavy,
                  border: Border.all(color: _kTrustGold),
                  borderRadius: BorderRadius.circular(8),
                ),
                child: AppText(
                  highlightBadge!,
                  style: const TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w600,
                    color: Colors.white,
                  ),
                ),
              ),
            ],
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                _InfoChip(icon: Icons.currency_rupee, label: formattedPrice),
                _InfoChip(icon: Icons.schedule, label: estimatedTime),
                if (completedJobs != null)
                  _InfoChip(
                    icon: Icons.work_history,
                    label: '${completedJobs!}+ jobs',
                  ),
              ],
            ),
            if (activeAddons.isNotEmpty) ...[
              const SizedBox(height: 10),
              Wrap(
                spacing: 6,
                runSpacing: 6,
                children: activeAddons
                    .map(
                      (addon) => Container(
                        padding: const EdgeInsets.symmetric(
                          horizontal: 9,
                          vertical: 4,
                        ),
                        decoration: BoxDecoration(
                          color: _kTrustIvory,
                          borderRadius: BorderRadius.circular(8),
                          border: Border.all(color: _kTrustGold),
                        ),
                        child: AppText(
                          '+ $addon',
                          style: const TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: _kTrustNavy,
                          ),
                        ),
                      ),
                    )
                    .toList(),
              ),
            ],
            if (siteNote != null && siteNote!.trim().isNotEmpty) ...[
              const SizedBox(height: 10),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(10),
                decoration: BoxDecoration(
                  color: _kTrustIvory,
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: _kTrustBorder),
                ),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(
                      Icons.notes_rounded,
                      size: 16,
                      color: _kTrustNavy,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: AppText(
                        'Site note: ${siteNote!.trim()}',
                        style: const TextStyle(
                          fontSize: 12,
                          fontWeight: FontWeight.w500,
                          color: _kTrustNavy,
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ],
            const SizedBox(height: 10),
            AppText(
              extraNote,
              style: const TextStyle(
                fontSize: 12,
                height: 1.35,
                color: Color(0xFF4B5563),
              ),
            ),
            if (onBookPressed != null) ...[
              const SizedBox(height: 12),
              SizedBox(
                width: double.infinity,
                child: ElevatedButton(
                  onPressed: onBookPressed,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: _kTrustNavy,
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                      side: const BorderSide(color: _kTrustGold),
                    ),
                  ),
                  child: const AppText('Review & Book'),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _InfoChip extends StatelessWidget {
  final IconData icon;
  final String label;

  const _InfoChip({required this.icon, required this.label});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: _kTrustIvory,
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: _kTrustBorder),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 14, color: _kTrustGold),
          const SizedBox(width: 4),
          AppText(
            label,
            style: const TextStyle(
              fontSize: 12,
              fontWeight: FontWeight.w600,
              color: _kTrustNavy,
            ),
          ),
        ],
      ),
    );
  }
}
