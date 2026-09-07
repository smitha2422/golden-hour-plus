/**
 * offlineStorage.js
 * Local-First Data Storage & Background Sync Queue (Section 11.5).
 * Stores profile, symptom logs, and emergency dispatch events locally in AsyncStorage/SQLite.
 * Automatically syncs queued events to the backend whenever internet connectivity is restored.
 */

import AsyncStorage from "@react-native-async-storage/async-storage";
import { api } from "../api";

const QUEUE_KEY = "offline_sync_queue";
const LOGS_KEY = "offline_symptom_logs";
const CACHED_PROFILE_KEY = "offline_cached_profile";
const CACHED_CONTACTS_KEY = "offline_cached_contacts";

export const offlineStorage = {
  // Save user profile locally
  async cacheProfile(profile) {
    try {
      await AsyncStorage.setItem(CACHED_PROFILE_KEY, JSON.stringify(profile));
    } catch (e) {
      console.warn("Could not cache profile:", e.message);
    }
  },

  // Get cached user profile
  async getCachedProfile() {
    try {
      const data = await AsyncStorage.getItem(CACHED_PROFILE_KEY);
      return data ? JSON.parse(data) : null;
    } catch (e) {
      return null;
    }
  },

  // Save contacts locally
  async cacheContacts(contacts) {
    try {
      await AsyncStorage.setItem(CACHED_CONTACTS_KEY, JSON.stringify(contacts));
    } catch (e) {
      console.warn("Could not cache contacts:", e.message);
    }
  },

  // Get cached contacts
  async getCachedContacts() {
    try {
      const data = await AsyncStorage.getItem(CACHED_CONTACTS_KEY);
      return data ? JSON.parse(data) : [];
    } catch (e) {
      return [];
    }
  },

  // Record an offline symptom or emergency event to sync queue
  async enqueueEvent(eventType, payload) {
    try {
      const existing = await AsyncStorage.getItem(QUEUE_KEY);
      const queue = existing ? JSON.parse(existing) : [];
      queue.push({
        id: `offline_${Date.now()}_${Math.random().toString(36).substr(2, 4)}`,
        type: eventType,
        payload: payload,
        timestamp: new Date().toISOString(),
      });
      await AsyncStorage.setItem(QUEUE_KEY, JSON.stringify(queue));
      console.log(`[OFFLINE QUEUE] Enqueued ${eventType} event for background sync.`);
    } catch (e) {
      console.warn("Could not enqueue offline event:", e.message);
    }
  },

  // Drain and sync all queued offline events to the cloud backend
  async syncQueuedDataToBackend() {
    try {
      const existing = await AsyncStorage.getItem(QUEUE_KEY);
      if (!existing) return { synced: 0 };
      const queue = JSON.parse(existing);
      if (queue.length === 0) return { synced: 0 };

      console.log(`[OFFLINE SYNC] Syncing ${queue.length} queued events to cloud backend...`);
      const remaining = [];
      let syncedCount = 0;

      for (const item of queue) {
        try {
          if (item.type === "process_symptom") {
            await api.processSymptom(item.payload);
            syncedCount++;
          } else if (item.type === "trigger_emergency") {
            await api.triggerEmergency(item.payload);
            syncedCount++;
          }
        } catch (err) {
          // If backend still unreachable, keep in queue
          console.log(`Sync failed for item ${item.id}, retaining in queue.`);
          remaining.push(item);
        }
      }

      await AsyncStorage.setItem(QUEUE_KEY, JSON.stringify(remaining));
      console.log(`[OFFLINE SYNC] Successfully synced ${syncedCount} events to backend.`);
      return { synced: syncedCount, remaining: remaining.length };
    } catch (e) {
      console.warn("Error during background sync:", e.message);
      return { error: e.message };
    }
  },
};
