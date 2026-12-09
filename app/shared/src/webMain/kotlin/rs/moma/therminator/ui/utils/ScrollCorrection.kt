package rs.moma.therminator.ui.utils

import androidx.compose.foundation.lazy.LazyListState

internal actual suspend fun LazyListState.correctScrollPosition(index: Int, offset: Int) {
    requestScrollToItem(index, offset)
    scroll { scrollBy(0f) }
}
