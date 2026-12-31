import org.jetbrains.kotlin.gradle.targets.js.yarn.YarnPlugin
import org.jetbrains.kotlin.gradle.targets.js.yarn.YarnRootExtension
import org.jetbrains.kotlin.gradle.targets.wasm.yarn.WasmYarnPlugin
import org.jetbrains.kotlin.gradle.targets.wasm.yarn.WasmYarnRootExtension

plugins {
    // this is necessary to avoid the plugins to be loaded multiple times
    // in each subproject's classloader
    alias(libs.plugins.androidMultiplatformLibrary) apply false
    alias(libs.plugins.composeMultiplatform) apply false
    alias(libs.plugins.kotlinMultiplatform) apply false
    alias(libs.plugins.androidApplication) apply false
    alias(libs.plugins.composeCompiler) apply false
}

plugins.withType<YarnPlugin> {
    the<YarnRootExtension>().apply {
        resolution("**/karma-webpack/minimatch", "11.0.31")
        resolution("serialize-javascript", "7.1.7")
        resolution("**/mocha/minimatch", "11.0.31")
        resolution("**/mocha/glob", "15.0.20")
        resolution("diff", "8.0.4")
        resolution("ws", "8.23.4")
    }
}

plugins.withType<WasmYarnPlugin> {
    the<WasmYarnRootExtension>().resolution("ws", "8.23.4")
}