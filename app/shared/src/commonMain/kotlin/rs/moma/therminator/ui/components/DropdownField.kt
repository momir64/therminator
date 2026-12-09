package rs.moma.therminator.ui.components

import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.ExposedDropdownMenu
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.material3.Text
import androidx.compose.ui.Modifier

@Composable
fun DropdownField(
    label: String,
    value: Int,
    options: List<Pair<Int, String>>,
    modifier: Modifier = Modifier.fillMaxWidth(),
    onSelect: (Int) -> Unit
) {
    var expanded by remember { mutableStateOf(false) }
    val text = options.first { it.first == value }.second

    ExposedDropdownMenuBox(expanded, { expanded = !expanded }, modifier = modifier) {
        OutlinedTextField(
            value = text,
            onValueChange = {},
            readOnly = true,
            label = { Text(label) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(expanded) },
            modifier = Modifier.menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable, enabled = true)
        )
        ExposedDropdownMenu(expanded, { expanded = false }) {
            options.forEach {
                DropdownMenuItem(
                    text = { Text(it.second) },
                    onClick = {
                        onSelect(it.first)
                        expanded = false
                    }
                )
            }
        }
    }
}