SCENE_STATUSES = ("pending", "approved", "rejected")
SCENE_STATUS_FILTERS = SCENE_STATUSES + ("unchecked",)
SCENE_DECISIONS = ("approved", "rejected")


class Scenes:
    """
    The quality of satellite imagery, per scene.

    A scene is one acquisition of a field by one source (a layer stack): its bands
    and the maps made from them are its layers. A scene of a source with a quality
    check is 'pending' until it is approved or rejected, and its layers only show in
    the layer lists once it is approved. Scenes that are never checked have no
    quality status.
    """

    def _check_decision(self, status, reason):
        if status not in SCENE_DECISIONS:
            raise ValueError(f"status must be one of {SCENE_DECISIONS}")
        if status == "rejected" and not reason:
            raise ValueError("reason is required when status is 'rejected'")

    def _decision_payload(self, status, reason=None, note=None):
        self._check_decision(status, reason)
        payload = {"status": status}
        if reason is not None: payload["reason"] = reason
        if note is not None: payload["note"] = note
        return payload

    def scenes(self, field_id, layer_source_id=None, status=None, start=None, end=None,
               page=None, limit=None, order=None):
        """
        Get the scenes of a field with their quality status.
        Args:
            field_id (str): UUID of the field.
            layer_source_id (str, optional): Only scenes of this source, e.g. Planet.
            status (str or list[str], optional): Only scenes with one of these
                statuses: 'pending', 'approved', 'rejected', or 'unchecked' for
                scenes without a quality status.
            start (str, optional): Only scenes acquired at or after this moment
                (ISO 8601).
            end (str, optional): Only scenes acquired at or before this moment
                (ISO 8601).
            page (int, optional): Page number (default 1).
            limit (int, optional): Scenes per page, 500 at most. Omit to return all.
            order (str, optional): 'asc' or 'desc' on the acquisition time
                (default 'desc': newest first).
        Returns:
            pd.DataFrame or list: The scenes, each with its layer stack id, source,
            acquisition time, quality (None when the scene is not checked) and
            number of layers.
        """
        endpoint = f"fields/{field_id}/scenes"
        params = {}
        if layer_source_id: params["layer_source_id"] = layer_source_id
        if status:
            statuses = [status] if isinstance(status, str) else list(status)
            unknown = [s for s in statuses if s not in SCENE_STATUS_FILTERS]
            if unknown:
                raise ValueError(f"status must be one of {SCENE_STATUS_FILTERS}")
            params["status"] = statuses
        if start: params["start"] = start
        if end: params["end"] = end
        if page: params["page"] = page
        if limit: params["limit"] = limit
        if order: params["order"] = order
        data = self._get_paged(endpoint, params=params)
        return self._format_output(data)

    def scene_decide(self, layer_stack_id, status, reason=None, note=None):
        """
        Approve or reject one scene. Rejecting a scene hides all its layers from
        the layer lists; approving it shows them again.
        Args:
            layer_stack_id (int): The scene's id: its layer stack.
            status (str): 'approved' or 'rejected'.
            reason (str, optional): Why the scene is rejected; required when status
                is 'rejected'. The API docs list the reasons it accepts.
            note (str, optional): Free-text explanation.
        Returns:
            dict: The scene's quality status.
        """
        endpoint = f"scenes/{layer_stack_id}/quality"
        data = self._put(endpoint, self._decision_payload(status, reason, note))
        return data

    def scene_approve(self, layer_stack_id, note=None):
        """
        Approve one scene, so its layers show in the layer lists.
        Args:
            layer_stack_id (int): The scene's id: its layer stack.
            note (str, optional): Free-text explanation.
        Returns:
            dict: The scene's quality status.
        """
        return self.scene_decide(layer_stack_id, "approved", note=note)

    def scene_reject(self, layer_stack_id, reason, note=None):
        """
        Reject one scene, so its layers are left out of the layer lists.
        Args:
            layer_stack_id (int): The scene's id: its layer stack.
            reason (str): Why the scene is rejected. The API docs list the reasons
                it accepts.
            note (str, optional): Free-text explanation.
        Returns:
            dict: The scene's quality status.
        """
        return self.scene_decide(layer_stack_id, "rejected", reason=reason, note=note)

    def field_scenes_decide(self, field_id, decisions):
        """
        Approve or reject several scenes of a field at once. All scenes must belong
        to the field and every rejection needs a reason, otherwise nothing is
        changed.
        Args:
            field_id (str): UUID of the field.
            decisions (list[dict]): One dict per scene, with 'layer_stack_id' (int),
                'status' ('approved' or 'rejected') and optionally 'reason'
                (required for a rejection) and 'note'. 1000 at most.
        Returns:
            list: The quality status of each scene.
        """
        endpoint = f"fields/{field_id}/scenes/quality"
        payload = {"decisions": []}
        for decision in decisions:
            if "layer_stack_id" not in decision:
                raise ValueError("every decision needs a 'layer_stack_id'")
            item = self._decision_payload(decision.get("status"), decision.get("reason"), decision.get("note"))
            payload["decisions"].append({"layer_stack_id": int(decision["layer_stack_id"]), **item})
        if not payload["decisions"]:
            raise ValueError("decisions must hold at least one scene")
        data = self._put(endpoint, payload)
        return data

    def scenes_provider_filtered_sync(self, field_id, active_only=False):
        """
        Record the scenes the provider itself dropped for a field, as rejected
        scenes without layers. For Planet: the scenes its cloud filter did not
        deliver, read from the results of the field's Planet subscriptions. Each
        gets the reason 'provider_filter', decided by 'planet'. Safe to call again:
        scenes that are already recorded, or that were delivered after all, are
        left alone.
        Args:
            field_id (str): UUID of the field.
            active_only (bool, optional): Only read subscriptions that still run or
                ended at most a week ago. Default False: all of the field's
                subscriptions.
        Returns:
            dict: Counts only: subscriptions, results_read, filtered, recorded,
            already_recorded, delivered, unreadable.
        """
        endpoint = f"fields/{field_id}/scenes/provider-filtered/sync"
        if active_only:
            endpoint += "?active_only=true"
        data = self._post(endpoint)
        return data
