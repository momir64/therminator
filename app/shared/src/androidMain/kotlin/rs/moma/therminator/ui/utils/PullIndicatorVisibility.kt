package rs.moma.therminator.ui.utils

internal actual fun shouldShowPullIndicator(isRefreshing: Boolean, distanceFraction: Float): Boolean =
    isRefreshing || distanceFraction > 0f
