// The action policy parser accepts these only via the group-notice profile.
function localSelectableAction(name) {
  return !["_get_group_notice","_send_group_notice","_del_group_notice"].includes(name);
}
