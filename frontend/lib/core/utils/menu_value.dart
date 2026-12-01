/// [value] if it is one of [options], else null.
///
/// For a menu whose items come from data that can change under it, such as a
/// student picker: when the selected student is removed elsewhere (deleted,
/// or taken with a parent's account) and the list refreshes, the old id is no
/// longer an item and Flutter's DropdownButton throws, which replaced the whole
/// Fees → Payments tab. Pass the result as the menu's value and use the same
/// result to filter, so the menu and the list agree; then clear the stored
/// selection.
T? presentOrNull<T extends Object>(T? value, Iterable<T> options) =>
    value != null && options.contains(value) ? value : null;
