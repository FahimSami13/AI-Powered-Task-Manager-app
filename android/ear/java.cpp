// Ear.java talks to ear.cpp through this.
#include <jni.h>

#include <algorithm>

#include "ear.h"

#define FROM_JAVA(type, name) extern "C" JNIEXPORT type JNICALL Java_app_mytasks_taskmanager_Ear_##name

FROM_JAVA(jlong, open)(JNIEnv* env, jclass, jbyteArray model) {
    const jsize size = env->GetArrayLength(model);
    jbyte* bytes = env->GetByteArrayElements(model, nullptr);
    Ear* ear = new Ear("libonnxruntime.so", bytes, static_cast<size_t>(size));
    env->ReleaseByteArrayElements(model, bytes, JNI_ABORT);
    if (!ear->ready()) {
        const std::string why = ear->wrong();
        delete ear;
        env->ThrowNew(env->FindClass("java/lang/IllegalStateException"), why.c_str());
        return 0;
    }
    return reinterpret_cast<jlong>(ear);
}

/** The surest of the newest moments, 0 to 1, or -1 when there is nothing new yet. */
FROM_JAVA(jfloat, hear)(JNIEnv* env, jclass, jlong ear, jshortArray sound, jint count) {
    jshort* values = env->GetShortArrayElements(sound, nullptr);
    const std::vector<float> sure = reinterpret_cast<Ear*>(ear)->hear(values, count);
    env->ReleaseShortArrayElements(sound, values, JNI_ABORT);
    return sure.empty() ? -1.f : *std::max_element(sure.begin(), sure.end());
}

FROM_JAVA(void, again)(JNIEnv*, jclass, jlong ear) { reinterpret_cast<Ear*>(ear)->again(); }

FROM_JAVA(void, close)(JNIEnv*, jclass, jlong ear) { delete reinterpret_cast<Ear*>(ear); }
