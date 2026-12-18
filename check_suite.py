"""Run the renderer suite with an explicit backend and skip policy."""
import argparse
import json
from pathlib import Path
import unittest

import native_backend as native

NATIVE_ONLY = {
    "test_scale_preview.ScalePreviewTest.test_matches_upstream",
    "test_scale_preview.ScalePreviewTest.test_reused_preview_grows_from_zero",
    "test_scale_preview.ScalePreviewTest.test_singular_scales_in_grouped_orbits",
    "test_speed.Playback.test_wind_changes_points_only",
    "test_speed.Playback.test_relight_for_deformation_or_material_change",
    "test_speed.Playback.test_custom_lighting_gets_the_updated_points",
    "test_speed.Playback.test_wind_receiver_and_moving_caster",
    "test_speed.Playback.test_fused_winding_matches_explicit_swaps",
    "test_speed.Playback.test_older_library_uses_orientation_fallback",
    "test_ortho.Native.test_preview_seeks",
    "test_ortho.Native.test_textures_ground_and_lighting",
    "test_dataset.Native.test_preview_retains_buffers",
    "test_dataset.Native.test_shaded_preview_and_numpy_ownership",
    "test_dataset.Native.test_atmosphere_keeps_geometry",
    "test_textures.Native.test_all_cameras",
    "test_textures.Native.test_pose_and_seek",
    "test_textures.Native.test_shadows_and_cached_draw",
    "test_textures.Native.test_repeated_clipped_vertex_tint",
    "test_textures.Native.test_texture_table_validation",
    "test_install.Native.test_canonical_numbers",
    "test_install.Native.test_unsupported_numbers",
    "test_install.Native.test_face_order",
    "test_install.Native.test_replay_and_memory",
    "test_kit.Native.test_round2_relative_cli",
    "test_kit.Native.test_buffers_preserve_rgb",
    "test_kit.Native.test_mug_exports",
    "test_stability.StableNative.test_live_cache_noncasters",
    "test_stability.StableNative.test_live_cache_reprojection",
    "test_stability.StableNative.test_cached_and_full_paths",
    "test_stability.StableNative.test_cache_reject_and_recover",
    "test_stability.StableNative.test_orrery_and_backward_seek",
    "test_stability.StableNative.test_wind_with_shaft_shadows",
    "test_framing.GalleryFraming.test_fair_sweep",
    "test_framing.GalleryFraming.test_fair_search_and_seek",
    "test_framing.GalleryFraming.test_kelp",
    "test_atmosphere.Frames.test_cached_shadow_and_seagrass",
    "test_seagrass.SeagrassDraw.test_frames_and_seeks",
    "test_seagrass.SeagrassDraw.test_shaded_frame_and_reference_shadow",
    "test_seagrass.SeagrassDraw.test_static_shadow_cache_invalidates",
    "test_noise.NoiseDraw.test_pinned_frames",
    "test_noise.NoiseDraw.test_shaded_seek",
    "test_profiles.ProfileDraw.test_pinned_playback_and_picking",
    "test_profiles.ProfileDraw.test_pick_through_a_cut",
    "test_profiles.ProfileDraw.test_watch_shaded_and_fixed_cameras",
    "test_fair.FairDraw.test_saved_views_and_high_face_ids",
    "test_fair.FairDraw.test_retained_shading_and_picking",
    "test_fair.FairDraw.test_flow_excludes_pure_orbit_batch",
    "test_camera.CameraDraw.test_both_renderers_across_clipped_views",
    "test_camera.CameraDraw.test_override_does_not_change_snapshot",
    "test_camera.CameraDraw.test_equivalent_orbit_and_position",
    "test_desk.DeskDraw.test_saved_views_and_seeks",
    "test_desk.DeskDraw.test_fixed_tick_and_pattern_controls",
    "test_desk.DeskDraw.test_internal_lens_elements",
    "test_desk.DeskDraw.test_orbit_optimization_excludes_spin",
    "test_desk.DeskDraw.test_retained_mesh",
    "test_phone.PhoneDraw.test_fast_saved_frames",
    "test_phone.PhoneDraw.test_remove_display_and_island",
    "test_phone.PhoneDraw.test_texture_disabled_control",
    "test_phone.PhoneDraw.test_screen_projection_and_occlusion",
    "test_phone.PhoneDraw.test_shaded_playback_and_backwards",
    "test_city.CityDraw.test_saved_frames_and_backward_seek",
    "test_city.CityDraw.test_remove_each_blimp_part",
    "test_city.CityDraw.test_retained_and_fresh_shaded",
    "test_station.StationDraw.test_colored_preview_clipping_and_picking",
    "test_station.StationDraw.test_native_color_payload_and_ground",
    "test_station.StationDraw.test_reference_views_and_backward_seek",
    "test_station.StationDraw.test_retained_emission_and_shadows",
    "test_playback.Playback.test_castle_sparse_swing",
    "test_playback.Playback.test_chess_shared_orbit",
    "test_playback.Playback.test_ground_clipping_and_visibility",
    "test_playback.Playback.test_kai_adapter_uses_vertex_colors",
    "test_playback.Playback.test_no_flat_and_hidden_mover",
    "test_playback.Playback.test_old_native_library",
    "test_playback.Playback.test_snapshots_and_failed_seek",
    "test_playback.Playback.test_static_empty_and_no_shadows",
    "test_profile.SharedOrbit.test_entire_chess_orbit_and_seek",
    "test_profile.SharedOrbit.test_fallbacks",
    "test_profile.SharedOrbit.test_missing_optional_library_symbols",
    "test_profile.SharedOrbit.test_nonuniform_rotations_ground_and_clipping",
    "test_profile.SharedOrbit.test_old_snapshot_and_failure_atomicity",
    "test_profile.SharedOrbit.test_zero_speed_and_complete_turns",
    "test_defaults.PreviewMatchesUpstream.test_coplanar_clipped_and_direct_picking",
    "test_defaults.PreviewMatchesUpstream.test_preview_and_shaded_agree_on_objects",
    "test_defaults.PreviewMatchesUpstream.test_reference_views",
    "test_defaults.PreviewMatchesUpstream.test_shadow_cache_with_floor",
    "test_scene_orbit.OrbitRendering.test_cache_area_and_recovery",
    "test_scene_orbit.OrbitRendering.test_pinned_preview_loop_and_backwards",
    "test_scene_orbit.OrbitRendering.test_shaded_numpy_and_native",
    "test_scene_orbit.OrbitRendering.test_shared_lighting_and_mixed_fallback",
    "test_scene_orbit.OrbitRendering.test_undeclared_orbit_invalidates_static_layer",
    "test_shadow_cache.CachedShadows.test_disappearance_and_return",
    "test_shadow_cache.CachedShadows.test_draw_api_and_capture",
    "test_shadow_cache.CachedShadows.test_edit_fallback_and_recovery",
    "test_shadow_cache.CachedShadows.test_off_camera",
    "test_shadow_cache.CachedShadows.test_partial_cast_switch_and_id_types",
    "test_shadow_cache.CachedShadows.test_saved_castle_poses",
    "test_shadow_cache.CachedShadows.test_undeclared_mover_rebuilds",
    "test_motion.MotionPreview.test_flat_and_smooth_blocks_match_fresh_clipped_draws",
    "test_motion.MotionPreview.test_fresh_shadow_maps_and_shaded_frames",
    "test_motion.MotionPreview.test_full_sweep",
    "test_motion.MotionPreview.test_removal_masks",
    "test_motion.MotionPreview.test_seek_is_atomic_and_retains_old_visibility",
    "test_fog.PreviewFog.test_reference_probes",
    "test_fog.PreviewFog.test_one_sided_and_two_sided_layouts",
    "test_fog.PreviewFog.test_camera_change_and_return",
    "test_fog.PreviewFog.test_sweep_color_depth_and_face_ids",
    "test_lighting.CastleLighting.test_full_preview_sweep",
    "test_lighting.CastleLighting.test_shadow_map_against_full_redraw",
    "test_castle.Castle.test_native_preview_and_individual_removal",
    "test_cpu3d.TestRenderer.test_native_and_numpy",
    "test_cpu3d.TestRenderer.test_native_triangles",
    "test_cpu3d.TestRenderer.test_invalid_index",
    "test_preview.TestOrbit.test_against_cpu3d_fast",
    "test_preview.TestOrbit.test_preview_reuse_and_near_plane",
    "test_robot.LiveShadows.test_walk_and_seeks",
    "test_robot.LiveShadows.test_scene_edits",
    "test_robot.LiveShadows.test_alternating_area_fallback",
    "test_selective.Selective.test_native_reuse_and_source_order",
}


def check_result(result, workers):
    skipped = sorted(test.id() for test, _ in result.skipped)
    expected = [] if workers else sorted(NATIVE_ONLY)
    if skipped != expected:
        raise SystemExit(f"Unexpected skips. Expected {expected}, got {skipped}")
    if not result.wasSuccessful() or result.testsRun <= len(skipped):
        raise SystemExit("Test suite failed or no tests ran")
    return dict(worker_limit=workers, discovered=result.testsRun,
                passed=result.testsRun-len(skipped), skipped=skipped)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, required=True, choices=(0, 1, 8),
                        help="0 requires a clean NumPy-only checkout")
    parser.add_argument("--record", type=Path)
    args = parser.parse_args()
    if native.threads() != args.workers or (not args.workers and native._PATH.exists()):
        parser.error(f"Expected {args.workers} native workers, got {native.threads()}. "
                     f"Check {native._PATH.name} and OMP_NUM_THREADS.")
    suite = unittest.defaultTestLoader.discover(str(Path(__file__).resolve().parent))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = check_result(result, args.workers)
    if args.record:
        args.record.write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
