package rs.moma.therminator.ui.utils

import androidx.compose.foundation.lazy.LazyListState

internal expect suspend fun LazyListState.correctScrollPosition(index: Int, offset: Int)
